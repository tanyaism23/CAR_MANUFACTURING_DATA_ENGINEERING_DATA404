import json
import sys
import time

import boto3

from etl.bronze_to_silver import read_state, session
from etl.cdc import require
from etl.checks import snapshot
from etl.contracts import KEYS, utc
from etl.gold import check_gold, spark_star
from etl.redshift import publish, verify_live
from ingestion.upload_to_s3 import get


def main(args):
    start = time.monotonic()
    spark = session()
    bucket, db, day, run, warehouse, secret = [
        args[k] for k in ("bucket", "database", "batch", "run", "warehouse", "secret")
    ]
    s3 = boto3.client("s3")
    proof = json.loads(get(s3, bucket, f"audit/{run}/verification.json"))
    require(proof["status"] == "PASS" and proof["batch"] == day, "Missing Athena gate")
    state = read_state(spark, db)
    for t in KEYS:
        spark.table(f"glue_catalog.{db}.{t}").createOrReplaceTempView("src_" + t)
    tables = spark_star(spark)
    check_gold(state, tables)
    query = publish(warehouse, secret, tables, day, proof["operations"])
    results = verify_live(warehouse, secret, day)
    report = dict(
        batch=day,
        source=db,
        stage="gold",
        processed_at=utc(),
        status="PASS",
        statement=query,
        duration_seconds=time.monotonic() - start,
        results=results,
        counts={t: len(v) for t, v in tables.items()},
        source_totals=snapshot(state),
        operations=proof["operations"],
    )
    data = json.dumps(report, default=str)
    s3.put_object(Bucket=bucket, Key=f"audit/{run}/gold.json", Body=data.encode())
    print(data)


if __name__ == "__main__":
    from awsglue.utils import getResolvedOptions

    main(
        getResolvedOptions(
            sys.argv, ["batch", "bucket", "database", "run", "warehouse", "secret"]
        )
    )
