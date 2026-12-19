"""Glue 5.0 entry point. Spark performs typed materialization and Iceberg MERGE."""

import json
import sys
import time
from datetime import datetime

import boto3

from etl.cdc import reduce_batch, require
from etl.checks import compare, empty, reconcile
from etl.contracts import DAYS, KEYS, key, schema
from ingestion.upload_to_s3 import validate


def session():
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )


def collect_utc(frame):
    # Windows local time conversion is unreliable at the UTC epoch. Project in Spark first.
    timestamps = {n for n, kind in frame.dtypes if kind == "timestamp"}
    values = frame.selectExpr(
        *[
            f"CAST(`{n}` AS STRING) AS `{n}`" if n in timestamps else f"`{n}`"
            for n in frame.columns
        ]
    ).collect()
    return [
        {
            n: (datetime.fromisoformat(x) if x and n in timestamps else x)
            for n, x in row.asDict().items()
        }
        for row in values
    ]


def read_state(spark, db):
    result = empty()
    for t in KEYS:
        frame = spark.table(f"glue_catalog.{db}.{t}")
        rows = collect_utc(frame)
        result[t] = {key(t, r): r for r in rows}
        require(len(rows) == len(result[t]), "DUPLICATE_" + t)
    return result


def spark_records(spark, rows, ddl):
    # Embed bounded release rows as hex constants. Parse timestamps in the UTC SQL session.
    data = ",".join(
        "('" + json.dumps(r, default=str).encode().hex() + "')" for r in rows
    )
    return spark.sql(f"""SELECT parsed.* FROM
        (SELECT from_json(decode(unhex(payload),'UTF-8'),'{ddl}') AS parsed
        FROM VALUES {data} AS raw(payload))""")


def merge(spark, db, table, rows):
    fields = schema(table)
    ddl = ", ".join(f"`{k}` {v}" for k, v in fields.items())
    name = f"glue_catalog.{db}.{table}"
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {name} ({ddl}) USING iceberg TBLPROPERTIES ('format-version'='2')"
    )
    current = {f.name: f.dataType.simpleString() for f in spark.table(name).schema}
    require(
        all(fields.get(k) == v for k, v in current.items()), "INCOMPATIBLE_" + table
    )
    for k, v in fields.items():
        if k not in current:
            spark.sql(f"ALTER TABLE {name} ADD COLUMN `{k}` {v}")
    # Select in physical order for additive schema releases.
    order = spark.table(name).columns
    spark_records(spark, rows, ddl).select(order).createOrReplaceTempView("updates")
    condition = " AND ".join(f"t.{k}=s.{k}" for k in KEYS[table].split())
    spark.sql(f"""MERGE INTO {name} t USING updates s ON {condition}
        WHEN MATCHED AND s.change_timestamp>t.change_timestamp THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *""")


def main(args, spark=None):
    start = time.monotonic()
    s3 = boto3.client("s3")
    day, bucket, db, run = [args[n] for n in ("batch", "bucket", "database", "run")]

    def write(k, obj):
        s3.put_object(Bucket=bucket, Key=k, Body=json.dumps(obj, default=str).encode())

    state = empty()
    for d in DAYS[: DAYS.index(day) + 1]:
        dq, rejects = reduce_batch(state, d, validate(s3, bucket, d))
        if rejects:
            write(f"quarantine/{day}/{run}/{d}.json", rejects)
        report = reconcile(state, dq)
        report.update(
            stage="silver", run=run, duration_seconds=time.monotonic() - start
        )
        write(f"audit/{run}/validation-{d}.json", report)
        if report["status"] != "PASS":
            write(f"audit/{run}/dq.json", report)
            raise ValueError("DataQualityFailure")
    spark = spark or session()
    for t, records in state.items():
        incoming = [r for r in records.values() if r["batch_id"] == day]
        if incoming:
            merge(spark, db, t, incoming)
    compare(state, read_state(spark, db))
    report.update(duration_seconds=time.monotonic() - start, stage="silver", run=run)
    write(f"audit/{run}/dq.json", report)
    print(json.dumps(report, default=str))


if __name__ == "__main__":
    from awsglue.utils import getResolvedOptions

    main(getResolvedOptions(sys.argv, ["batch", "bucket", "database", "run"]))
