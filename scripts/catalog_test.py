"""Local Spark integration test against authorized AWS catalog/S3 APIs. No Glue job submission."""

import argparse
import os
from pathlib import Path

import boto3
from pyspark.sql import SparkSession

from etl.bronze_to_silver import main
from etl.contracts import DAYS
from orchestration.batch_controller import authorize, read_control
from scripts.run_pipeline import outputs, run


def local_session(out):
    jars = [
        Path(".build", n + ".jar")
        for n in ("iceberg-spark-runtime-3.5_2.12", "iceberg-aws-bundle")
    ]
    assert all(p.is_file() for p in jars)
    catalog = "spark.sql.catalog.glue_catalog"
    options = {
        "spark.driver.extraClassPath": os.pathsep.join(str(p.resolve()) for p in jars),
        "spark.ui.enabled": "false",
        "spark.sql.session.timeZone": "UTC",
        "spark.sql.shuffle.partitions": "2",
        "spark.sql.extensions": "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        catalog: "org.apache.iceberg.spark.SparkCatalog",
        catalog + ".warehouse": f"s3://{out['bucket']}/silver/catalog_test/",
        catalog + ".catalog-impl": "org.apache.iceberg.aws.glue.GlueCatalog",
        catalog + ".io-impl": "org.apache.iceberg.aws.s3.S3FileIO",
        catalog + ".client.region": boto3.Session().region_name,
    }
    return (
        SparkSession.builder.master("local[2]")
        .appName("AutoPulse360-test")
        .config(map=options)
        .getOrCreate()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("days", nargs="+", choices=DAYS)
    days = parser.parse_args().days
    out = outputs()
    if out["scope"] != "catalog_test":
        raise RuntimeError("Use only with a dedicated integration-test stack")
    spark = local_session(out)
    try:
        for day in days:
            control, _ = read_control(
                boto3.client("s3"), out["bucket"], "checkpoints/catalog_test.json"
            )
            replay = authorize(control, day, "local")
            if not replay:
                main(
                    dict(
                        batch=day,
                        bucket=out["bucket"],
                        database=out["database"],
                        run="integration-" + day,
                    ),
                    spark,
                )
            run(out, day)
    finally:
        spark.stop()
