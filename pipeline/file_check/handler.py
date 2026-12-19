"""Validate landed CSV files and persist one audit record per checked file."""

import csv
import hashlib
import io
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import boto3


class FileCheckError(ValueError):
    """A source-file validation failure with an operator-readable reason."""

    def __init__(self, reason: str, record_count: int = 0) -> None:
        super().__init__(reason)
        self.reason = reason
        self.record_count = record_count


def load_schemas() -> dict[str, dict[str, Any]]:
    path = Path(__file__).with_name("expected_schemas.json")
    return json.loads(path.read_text(encoding="utf-8"))


def validate_bytes(content: bytes, source_spec: dict[str, Any]) -> dict[str, Any]:
    if not content:
        raise FileCheckError("EMPTY_FILE")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise FileCheckError("INVALID_UTF8") from error

    if text.lstrip().startswith(("[", "{")):
        raise FileCheckError("JSON_NOT_CSV")

    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), strict=True))
    except csv.Error as error:
        raise FileCheckError("MALFORMED_CSV") from error

    if not rows or not rows[0]:
        raise FileCheckError("EMPTY_FILE")

    record_count = max(0, len(rows) - 1)
    if len(rows) == 1:
        raise FileCheckError("EMPTY_DATA", record_count)

    variant = next(
        (
            name
            for name, headers in source_spec["variants"].items()
            if rows[0] == headers
        ),
        None,
    )
    if variant is None:
        raise FileCheckError("HEADER_MISMATCH", record_count)

    expected_width = len(source_spec["variants"][variant])
    if any(len(row) != expected_width for row in rows[1:]):
        raise FileCheckError("RAGGED_ROW", record_count)
    if any(not any(value.strip() for value in row) for row in rows[1:]):
        raise FileCheckError("BLANK_ROW", record_count)
    return {"variant": variant, "record_count": record_count}


def _checked_at() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log_key(run_id: str, source_file: str) -> str:
    safe_run = re.sub(r"[^A-Za-z0-9_.-]", "_", run_id)
    digest = hashlib.sha256(source_file.encode("utf-8")).hexdigest()
    return f"audit/file_log/{safe_run}-{digest}.json"


def _write_log(s3: Any, bucket: str, record: dict[str, Any]) -> None:
    key = _log_key(record["run_id"], record["source_file"])
    body = (json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n").encode()
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=body,
        ContentType="application/x-ndjson",
    )


def _source_objects(
    s3: Any, bucket: str, load_date: str, source: str, source_spec: dict[str, Any]
) -> list[str]:
    paginator = s3.get_paginator("list_objects_v2")
    found = []
    for variant in source_spec["variants"]:
        prefix = (
            f"bronze/source={source}/schema={variant}/load_date={load_date}/"
        )
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            found.extend(
                item["Key"]
                for item in page.get("Contents", [])
                if not item["Key"].endswith("/")
            )
    return sorted(found)


def check_files(
    s3: Any,
    cloudwatch: Any,
    bucket: str,
    load_date: str,
    run_id: str,
    sources: list[str],
    schemas: dict[str, dict[str, Any]],
    metric_namespace: str,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for source in sources:
        if source not in schemas:
            raise ValueError(f"Unknown source in file-check request: {source}")
        source_spec = schemas[source]
        keys = _source_objects(s3, bucket, load_date, source, source_spec)

        if not keys:
            record = {
                "source_file": (
                    f"s3://{bucket}/bronze/source={source}/load_date={load_date}/"
                ),
                "source": source,
                "schema_variant": None,
                "load_date": load_date,
                "run_id": run_id,
                "status": "FAILED",
                "reason": "MISSING_FILE",
                "record_count": 0,
                "checked_at": _checked_at(),
            }
            _write_log(s3, bucket, record)
            records.append(record)
            continue

        for key in keys:
            source_file = f"s3://{bucket}/{key}"
            response = s3.get_object(Bucket=bucket, Key=key)
            content = response["Body"].read()
            record = {
                "source_file": source_file,
                "source": source,
                "schema_variant": None,
                "load_date": load_date,
                "run_id": run_id,
                "status": "PASSED",
                "reason": None,
                "record_count": 0,
                "checked_at": _checked_at(),
            }
            try:
                result = validate_bytes(content, source_spec)
                path_variant = re.search(r"(?:^|/)schema=([^/]+)/", key)
                if path_variant is None or path_variant.group(1) != result["variant"]:
                    raise FileCheckError(
                        "SCHEMA_PATH_MISMATCH", result["record_count"]
                    )
                record["schema_variant"] = result["variant"]
                record["record_count"] = result["record_count"]
            except FileCheckError as error:
                record["status"] = "FAILED"
                record["reason"] = error.reason
                record["record_count"] = error.record_count
            _write_log(s3, bucket, record)
            records.append(record)

    failed = sum(record["status"] == "FAILED" for record in records)
    if failed:
        cloudwatch.put_metric_data(
            Namespace=metric_namespace,
            MetricData=[
                {
                    "MetricName": "BronzeFileFailures",
                    "Unit": "Count",
                    "Value": failed,
                }
            ],
        )
    return {
        "status": "COMPLETED_WITH_FAILURES" if failed else "SUCCEEDED",
        "load_date": load_date,
        "run_id": run_id,
        "checked_files": len(records),
        "failed_files": failed,
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    load_date = event["load_date"]
    try:
        parsed_date = date.fromisoformat(load_date)
    except (TypeError, ValueError) as error:
        raise ValueError("load_date must use YYYY-MM-DD") from error
    if parsed_date.isoformat() != load_date:
        raise ValueError("load_date must use YYYY-MM-DD")

    run_id = event["run_id"]
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    schemas = load_schemas()
    sources = event.get("sources", list(schemas))
    if not isinstance(sources, list) or not all(
        isinstance(source, str) for source in sources
    ):
        raise ValueError("sources must be a list of source names")
    if len(sources) != len(set(sources)):
        raise ValueError("sources must not contain duplicates")

    bucket = event.get("bucket") or os.environ["BUCKET"]
    result = check_files(
        boto3.client("s3"),
        boto3.client("cloudwatch"),
        bucket,
        load_date,
        run_id,
        sources,
        schemas,
        os.environ.get("METRIC_NAMESPACE", "AutoPulse360/Bronze"),
    )
    request_id = getattr(context, "aws_request_id", None)
    if request_id:
        result["lambda_request_id"] = request_id
    return result
