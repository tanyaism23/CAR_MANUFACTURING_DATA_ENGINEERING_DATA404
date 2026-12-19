"""Inspect live releases with read-only AWS requests. Local report is excluded from Git."""

import json
from pathlib import Path
from urllib.parse import urlparse

import boto3

from etl.cdc import require
from etl.contracts import DAYS, EXPECTED, KEYS
from ingestion.upload_to_s3 import get, validate
from scripts.run_pipeline import outputs


def evidence():
    out = outputs()
    name = out["machine"].split(":")[-1]
    s3 = boto3.client("s3")
    bucket = out["bucket"]
    iam = boto3.client("sts").get_caller_identity()
    data = dict(resources=out, identity=iam["Arn"], region=boto3.Session().region_name)
    data["public_block"] = s3.get_public_access_block(Bucket=bucket)[
        "PublicAccessBlockConfiguration"
    ]
    data["versioning"] = s3.get_bucket_versioning(Bucket=bucket)["Status"]
    data["encryption"] = s3.get_bucket_encryption(Bucket=bucket)[
        "ServerSideEncryptionConfiguration"
    ]["Rules"][0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
    require(
        all(data["public_block"].values()) and data["versioning"] == "Enabled",
        "S3 controls",
    )
    data["bronze"] = {
        d: {n: len(rows) for n, rows in validate(s3, bucket, d).items()} for d in DAYS
    }
    data["rule"] = boto3.client("events").describe_rule(Name=name)["State"]
    data["alarm"] = boto3.client("cloudwatch").describe_alarms(
        AlarmNames=[name + "-failure"]
    )["MetricAlarms"][0]["StateValue"]
    data["lambda"] = boto3.client("lambda").get_function_configuration(
        FunctionName=name
    )["State"]
    logs = boto3.client("logs")
    data["logs"] = {}
    for group in ["/aws/lambda/", "/aws/vendedlogs/states/"]:
        streams = logs.describe_log_streams(
            logGroupName=group + name, orderBy="LastEventTime", descending=True, limit=1
        )["logStreams"]
        data["logs"][group + name] = (
            streams[0].get("lastEventTimestamp") if streams else None
        )
    glue = boto3.client("glue")
    data["tables"] = {}
    for t in KEYS:
        info = glue.get_table(DatabaseName=out["database"], Name=t)["Table"]
        uri = urlparse(info["Parameters"]["metadata_location"])
        require(uri.netloc == bucket, "External metadata")
        meta = json.loads(get(s3, bucket, uri.path.lstrip("/")))
        require(meta["format-version"] == 2, "Expected Iceberg v2")
        data["tables"][t] = {
            "format": meta["format-version"],
            "location": meta["location"],
            "snapshot": meta.get("current-snapshot-id"),
        }
    sf = boto3.client("stepfunctions")
    runs = sf.list_executions(stateMachineArn=out["machine"], maxResults=50)[
        "executions"
    ]
    data["history"] = []
    for ex in reversed(runs):
        if ex["status"] != "SUCCEEDED":
            data["history"].append(dict(name=ex["name"], status=ex["status"]))
            continue
        run = ex["name"]
        info = json.loads(get(s3, bucket, f"audit/{run}/pass.json"))
        start = json.loads(get(s3, bucket, f"audit/{run}/start.json"))
        result = json.loads(get(s3, bucket, f"audit/{run}/final.json"))
        query = info["athena"]["id"]
        q = boto3.client("athena").get_query_execution(QueryExecutionId=query)[
            "QueryExecution"
        ]
        numbers = info["athena"]["results"]
        p, s, rev = EXPECTED[info["batch"]]
        require(
            q["Status"]["State"] == "SUCCEEDED"
            and (numbers["completed"], numbers["sold"], numbers["net"])
            == (p, s, rev * 100),
            "Invalid Athena evidence",
        )
        data["history"].append(
            dict(
                name=run,
                status=result["status"],
                scope=info["scope"],
                batch=info["batch"],
                replay=start["replay"],
                seconds=(ex["stopDate"] - ex["startDate"]).total_seconds(),
                query=query,
                engine=q["EngineVersion"]["EffectiveEngineVersion"],
                scanned=q["Statistics"]["DataScannedInBytes"],
                results=numbers,
                refresh=result["refresh"],
            )
        )
    data["checkpoint"] = json.loads(get(s3, bucket, f"checkpoints/{out['scope']}.json"))
    return data


if __name__ == "__main__":
    info = evidence()
    folder = Path("reports/live")
    folder.mkdir(exist_ok=True)
    (folder / "deployment.json").write_text(
        json.dumps(info, indent=2, default=str) + "\n"
    )
    print(json.dumps(info, indent=2, default=str))
