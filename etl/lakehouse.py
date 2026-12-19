"""Run on the SSM managed node. Checkpoint ownership is held by Lambda."""
import os,sys,json,time
import boto3
from pyspark.sql import SparkSession
from etl.bronze_to_silver import main,read_state,collect_utc
from etl.cdc import require,reduce_batch
from etl.checks import empty
from etl.contracts import KEYS,DAYS
from etl.gold import spark_star,check_gold,GRAIN
from ingestion.upload_to_s3 import get,validate

def start():
    cat="spark.sql.catalog.glue_catalog"
    options={
      "spark.driver.extraClassPath":"/opt/autopulse360/*",
      "spark.sql.extensions":"org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
      "spark.sql.session.timeZone":"UTC","spark.ui.enabled":"false",
      "spark.sql.shuffle.partitions":"1","spark.default.parallelism":"1",
      "spark.sql.adaptive.enabled":"false","spark.sql.codegen.wholeStage":"false",
      cat:"org.apache.iceberg.spark.SparkCatalog",
      cat+".catalog-impl":"org.apache.iceberg.aws.glue.GlueCatalog",
      cat+".io-impl":"org.apache.iceberg.aws.s3.S3FileIO",
      cat+".warehouse":"s3://"+os.environ["BUCKET"]+"/silver/ec2/",
      cat+".client.region":os.environ["AWS_REGION"]}
    return SparkSession.builder.master("local[1]").appName("AutoPulse360").config(map=options).getOrCreate()

def canonical(rows):
    return sorted(json.dumps(r,sort_keys=True,default=str) for r in rows)

def execute(day,run):
    t=time.monotonic()
    bucket,db,gold=[os.environ[k] for k in ("BUCKET","DATABASE","GOLD")]
    s3=boto3.client("s3")
    def owner():
        control=json.loads(get(s3,bucket,"checkpoints/ec2.json"))
        require(control.get("owner")==run and DAYS.index(day) in [control["index"],control["index"]+1],"LockLost")
        return control
    replay=owner()["index"]==DAYS.index(day)
    spark=start()
    try:
        if not replay:
            main(dict(batch=day,bucket=bucket,database=db,run=run),spark)
        state=read_state(spark,db)
        if replay:
            import copy
            candidate=copy.deepcopy(state)
            dq,bad=reduce_batch(candidate,day,validate(s3,bucket,day))
            require(not bad and candidate==state and dq.get("applied",0)==0,"Replay changed silver")
        for table in KEYS:
            spark.table(f"glue_catalog.{db}.{table}").createOrReplaceTempView("src_"+table)
        candidate=spark_star(spark)
        check_gold(state,candidate)
        changed=[]
        persisted={}
        for table in GRAIN:
            target=f"glue_catalog.{gold}.{table}"
            if not replay:
                spark.sql(f"CREATE TABLE IF NOT EXISTS {target} USING iceberg TBLPROPERTIES ('format-version'='2') AS SELECT * FROM {table} WHERE false")
            rows=collect_utc(spark.table(target))
            if canonical(rows)!=canonical(candidate[table]):
                require(not replay,"Gold drift during replay")
                owner()
                spark.sql(f"INSERT OVERWRITE {target} SELECT * FROM {table}")
                changed.append(table)
                rows=collect_utc(spark.table(target))
            require(canonical(rows)==canonical(candidate[table]),"Persisted mismatch "+table)
            persisted[table]=rows
        check_gold(state,persisted)
        info=dict(batch=day,run=run,replay=replay,status="PASS",changed=changed,
                  counts={k:len(v) for k,v in persisted.items()},seconds=round(time.monotonic()-t,2))
        owner()
        s3.put_object(Bucket=bucket,Key=f"audit/{run}/gold.json",Body=json.dumps(info).encode())
        print(json.dumps(info),flush=True)
    finally:
        spark.stop()

if __name__=="__main__":
    execute(*sys.argv[1:])
