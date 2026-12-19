import io
import json
from pathlib import Path

import pytest

from pipeline.file_check.handler import (
    FileCheckError,
    check_files,
    load_schemas,
    validate_bytes,
)


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = load_schemas()
VEHICLE = SCHEMAS["vehicle_master"]


@pytest.mark.parametrize(
    ("filename", "reason"),
    [
        ("changed_header.csv", "HEADER_MISMATCH"),
        ("json_array.json", "JSON_NOT_CSV"),
        ("empty_vehicle_master.csv", "EMPTY_FILE"),
    ],
)
def test_bad_files_fail_with_a_reason(filename, reason):
    content = (ROOT / "test_data" / "bronze" / filename).read_bytes()
    with pytest.raises(FileCheckError) as error:
        validate_bytes(content, VEHICLE)
    assert error.value.reason == reason


def test_valid_vehicle_master_reports_variant_and_count():
    content = (ROOT / "data" / "day1" / "vehicle_master.csv").read_bytes()
    assert validate_bytes(content, VEHICLE) == {
        "variant": "default",
        "record_count": 20,
    }


@pytest.mark.parametrize(
    ("source", "relative_path", "variant"),
    [
        ("vehicle_master", "day1/vehicle_master.csv", "default"),
        ("production_orders_cdc", "day1/production_orders_cdc.csv", "base"),
        ("dealer_sales", "day1/dealer_sales.csv", "base"),
        ("model_catalog", "day1/model_catalog.csv", "default"),
        ("plant_master", "day1/plant_master.csv", "default"),
        ("dealer_master", "day1/dealer_master.csv", "default"),
        ("calendar", "day1/calendar.csv", "default"),
        (
            "production_orders_cdc",
            "day2/fact_production_day2_incremental.csv",
            "delta",
        ),
        ("dealer_sales", "day2/fact_sales_day2_incremental.csv", "delta"),
        (
            "production_orders_cdc",
            "day3/fact_production_day3_incremental.csv",
            "delta",
        ),
        ("dealer_sales", "day3/fact_sales_day3_incremental.csv", "delta"),
    ],
)
def test_pinned_release_files_match_expected_schema(source, relative_path, variant):
    content = (ROOT / "data" / relative_path).read_bytes()
    result = validate_bytes(content, SCHEMAS[source])
    assert result["variant"] == variant
    assert result["record_count"] > 0


def test_production_cdc_accepts_both_contract_variants():
    variants = SCHEMAS["production_orders_cdc"]["variants"]
    base = (
        ",".join(variants["base"])
        + "\nPO1,VIN,PL1,2026-01-01,2026-01-02,,,IN PROGRESS,0,16,\n"
    )
    delta = (
        ",".join(variants["delta"])
        + "\nDAY2,2026-01-01T00:00:00,INSERT,PO1,VIN,PL1,2026-01-02,1,16,0,0,NONE,1\n"
    )
    assert (
        validate_bytes(base.encode(), SCHEMAS["production_orders_cdc"])["variant"]
        == "base"
    )
    assert (
        validate_bytes(delta.encode(), SCHEMAS["production_orders_cdc"])["variant"]
        == "delta"
    )


class FakePaginator:
    def __init__(self, objects):
        self.objects = objects

    def paginate(self, Bucket, Prefix):
        yield {
            "Contents": [
                {"Key": key}
                for key in self.objects
                if key.startswith(Prefix)
            ]
        }


class FakeS3:
    def __init__(self, objects):
        self.objects = objects
        self.logs = {}

    def get_paginator(self, operation):
        assert operation == "list_objects_v2"
        return FakePaginator(self.objects)

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        assert ContentType == "application/x-ndjson"
        self.logs[Key] = Body


class FakeCloudWatch:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, **request):
        self.metrics.append(request)


def test_bad_file_is_logged_and_check_returns_completed_with_failures():
    key = (
        "bronze/source=vehicle_master/schema=default/"
        "load_date=2026-12-19/changed_header.csv"
    )
    s3 = FakeS3(
        {key: (ROOT / "test_data" / "bronze" / "changed_header.csv").read_bytes()}
    )
    cloudwatch = FakeCloudWatch()

    result = check_files(
        s3,
        cloudwatch,
        "demo-bucket",
        "2026-12-19",
        "run-1",
        ["vehicle_master"],
        SCHEMAS,
        "AutoPulse360/Bronze",
    )

    assert result["status"] == "COMPLETED_WITH_FAILURES"
    assert result["failed_files"] == 1
    assert len(s3.logs) == 1
    logged = json.loads(next(iter(s3.logs.values())))
    assert logged["run_id"] == "run-1"
    assert logged["reason"] == "HEADER_MISMATCH"
    assert cloudwatch.metrics[0]["MetricData"][0]["Value"] == 1


@pytest.mark.parametrize(
    ("filename", "reason"),
    [
        ("changed_header.csv", "HEADER_MISMATCH"),
        ("json_array.json", "JSON_NOT_CSV"),
        ("empty_vehicle_master.csv", "EMPTY_FILE"),
    ],
)
def test_each_demo_bad_file_is_logged_as_failed(filename, reason):
    key = (
        "bronze/source=vehicle_master/schema=default/"
        f"load_date=2026-12-19/{filename}"
    )
    content = (ROOT / "test_data" / "bronze" / filename).read_bytes()
    s3 = FakeS3({key: content})

    result = check_files(
        s3,
        FakeCloudWatch(),
        "demo-bucket",
        "2026-12-19",
        "bad-file-run",
        ["vehicle_master"],
        SCHEMAS,
        "AutoPulse360/Bronze",
    )

    assert result["failed_files"] == 1
    assert json.loads(next(iter(s3.logs.values())))["reason"] == reason


def test_missing_source_is_logged_as_failure_without_raising():
    s3 = FakeS3({})
    cloudwatch = FakeCloudWatch()

    result = check_files(
        s3,
        cloudwatch,
        "demo-bucket",
        "2026-12-19",
        "run-2",
        ["vehicle_master"],
        SCHEMAS,
        "AutoPulse360/Bronze",
    )

    assert result["status"] == "COMPLETED_WITH_FAILURES"
    assert len(s3.logs) == 1
    assert json.loads(next(iter(s3.logs.values())))["reason"] == "MISSING_FILE"
