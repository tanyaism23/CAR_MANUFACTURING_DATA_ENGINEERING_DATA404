import json,os,re,time
import boto3
from etl.cdc import require
from etl.contracts import EXPECTED
from etl.gold import GRAIN,sql
from ingestion.upload_to_s3 import get

def command(event):
    client=boto3.client("ssm")
    instance=os.environ["RUNNER"]
    run=event["run"]
    require(re.fullmatch("[A-Za-z0-9_-]{1,80}",run),"Invalid execution name")
    if event["action"]=="launch":
        res=client.send_command(InstanceIds=[instance],DocumentName=os.environ["DOCUMENT"],
            Parameters={"Batch":[event["batch"]],"Run":[run]},TimeoutSeconds=120,
            CloudWatchOutputConfig=dict(CloudWatchLogGroupName=os.environ["ETL_LOG"],CloudWatchOutputEnabled=True))
        return dict(id=res["Command"]["CommandId"])
    try:
        info=client.get_command_invocation(CommandId=event["id"],InstanceId=instance)
    except client.exceptions.InvocationDoesNotExist:
        return dict(done=False)
    status=info["Status"]
    if status in ("Pending","InProgress","Delayed","Cancelling"):
        return dict(done=False)
    require(status=="Success",f"SSM {event['id']} {status}")
    return dict(done=True)

def gold_proof(s3,bucket,run,day,wg):
    proof=json.loads(get(s3,bucket,f"audit/{run}/gold.json"))
    require(proof["batch"]==day and proof["status"]=="PASS","Missing Gold evidence")
    api=boto3.client("athena")
    def query(statement):
        q=api.start_query_execution(QueryString=statement,WorkGroup=wg,
            QueryExecutionContext={"Database":os.environ["GOLD"]})["QueryExecutionId"]
        for _ in range(50):
            info=api.get_query_execution(QueryExecutionId=q)["QueryExecution"]
            status=info["Status"]
            if status["State"]=="SUCCEEDED":
                rows=api.get_query_results(QueryExecutionId=q)["ResultSet"]["Rows"]
                fields=[[v.get("VarCharValue") for v in r["Data"]] for r in rows]
                return dict(id=q,engine=info["EngineVersion"]["EffectiveEngineVersion"],values=dict(zip(*fields)))
            if status["State"] in ("FAILED","CANCELLED"):
                raise ValueError(q+" "+status.get("StateChangeReason",""))
            time.sleep(1)
        raise TimeoutError(q)
    checks=[f"(SELECT count(*) FROM {t}) AS {t}" for t in GRAIN]
    checks.extend(["(SELECT count(*) FROM fact_production p JOIN dim_vehicle v ON p.vehicle_key=v.vehicle_key JOIN dim_date d ON p.completion_date_key=d.date_key JOIN dim_plant l ON l.plant_key=p.plant_key JOIN dim_defect f ON f.defect_key=p.defect_key) AS production_join",
    "(SELECT count(*) FROM fact_sales s JOIN dim_dealer r ON r.dealer_key=s.dealer_key JOIN dim_vehicle v ON v.vehicle_key=s.vehicle_key JOIN dim_date d ON d.date_key=s.invoice_date_key) AS sales_join"])
    proof["tables"]=query("SELECT "+",".join(checks))
    p,s,n=EXPECTED[day]
    require({k:int(v) for k,v in proof["tables"]["values"].items()}==dict(proof["counts"],production_join=p,sales_join=s),"Gold count mismatch")
    proof["kpi"]=query(sql("athena").format(asof="2026-12-17"))
    from decimal import Decimal
    v=proof["kpi"]["values"]
    require((int(v["volume"]),int(v["units_sold"]),Decimal(v["revenue"]))==(p,s,n),"Gold totals mismatch")
    return proof
