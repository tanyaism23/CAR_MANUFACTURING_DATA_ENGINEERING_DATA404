"""Start Standard executions in order. Persist AWS evidence outside version control."""

import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path

import boto3

from ingestion.upload_to_s3 import get


def outputs():
    data = json.loads(
        subprocess.check_output(
            ["terraform", "-chdir=infrastructure", "output", "-json"]
        )
    )
    return {k: v["value"] for k, v in data.items()}


def run(out, day):
    client = boto3.client("stepfunctions")
    run_id = day + "-" + uuid.uuid4().hex
    arn = client.start_execution(
        stateMachineArn=out["machine"], name=run_id, input=json.dumps(dict(batch=day))
    )["executionArn"]
    print(arn, flush=True)
    path = Path("reports/live")
    path.mkdir(exist_ok=True)
    while True:
        execution = client.describe_execution(executionArn=arn)
        if execution["status"] != "RUNNING":
            break
        time.sleep(8)
    history = client.get_execution_history(executionArn=arn, maxResults=1000)["events"]
    (path / (run_id + ".json")).write_text(
        json.dumps(dict(execution=execution, history=history), default=str, indent=2)
    )
    if execution["status"] != "SUCCEEDED":
        for e in history:
            if "Failed" in e["type"]:
                print(str(e)[:1500])
        raise RuntimeError(execution["status"])
    result = json.loads(
        get(boto3.client("s3"), out["bucket"], f"audit/{run_id}/pass.json")
    )
    print(result["scope"], day, result["status"], result["athena"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("days", nargs="+", choices=["DAY1", "DAY2", "DAY3"])
    out = outputs()
    for day in p.parse_args().days:
        run(out, day)
