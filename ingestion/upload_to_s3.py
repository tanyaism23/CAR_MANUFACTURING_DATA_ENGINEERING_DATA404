"""Upload unchanged bytes with conditional writes. No replace or delete permission required."""

import argparse
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from etl.contracts import DAYS, batch_files, digest, utc, verify


def get(s3, bucket, k):
    return s3.get_object(Bucket=bucket, Key=k)["Body"].read()


def immutable(s3, bucket, k, body, meta):
    try:
        s3.put_object(
            Bucket=bucket,
            Key=k,
            Body=body,
            IfNoneMatch="*",
            Metadata={
                **meta,
                "sha256": digest(body),
                "load_ts": utc().isoformat() + "Z",
            },
        )
        status = "created"
    except ClientError as err:
        if err.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
            raise
        status = "exists"
    if get(s3, bucket, k) != body:
        raise ValueError("Immutable object mismatch: " + k)
    return status


def manifest(day):
    return [
        {
            "name": name,
            "key": f"bronze/batch={day}/source={s['table']}/{name}",
            "rows": s["rows"],
            "sha256": s["sha256"],
        }
        for name, s in batch_files(day).items()
    ]


def upload(s3, bucket, day):
    entries = manifest(day)
    for item in entries:
        name = item["name"]
        data = (Path("data") / day.lower() / name).read_bytes()
        verify(name, data, batch_files(day)[name])
        print(
            day,
            name,
            immutable(s3, bucket, item["key"], data, dict(source=name, batch_id=day)),
        )
    immutable(
        s3,
        bucket,
        f"manifests/{day}.json",
        json.dumps(entries, sort_keys=True).encode(),
        dict(batch_id=day, source="manifest"),
    )
    validate(s3, bucket, day)


def validate(s3, bucket, day):
    items = json.loads(get(s3, bucket, f"manifests/{day}.json"))
    if items != manifest(day):
        raise ValueError("Invalid manifest")
    return {
        i["name"]: verify(
            i["name"], get(s3, bucket, i["key"]), batch_files(day)[i["name"]]
        )
        for i in items
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bucket")
    args = parser.parse_args()
    for day in DAYS:
        upload(boto3.client("s3"), args.bucket, day)
