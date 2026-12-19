"""Read live AWS facts and validate all EC2 batch evidence."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import json
import boto3
from scripts.run_pipeline import outputs
from etl.contracts import EXPECTED,KEYS,DAYS
from etl.gold import GRAIN
from ingestion.upload_to_s3 import validate,get

def collect():
    out=outputs()
    assert out["scope"]=="ec2"
    bucket=out["bucket"]
    name=out["machine"].split(":")[-1]
    instance=out["runner_instance_id"]
    s3,glue,athena,ssm,sfn,ec2,logs=[boto3.client(x) for x in ("s3","glue","athena","ssm","stepfunctions","ec2","logs")]
    def read(key):
        return json.loads(get(s3,bucket,key))
    report={"resources":out,"region":boto3.Session().region_name}
    node=ec2.describe_instances(InstanceIds=[instance])["Reservations"][0]["Instances"][0]
    report.update(instance_type=node["InstanceType"],state=node["State"]["Name"],
        online=ssm.describe_instance_information(Filters=[dict(Key="InstanceIds",Values=[instance])])["InstanceInformationList"][0]["PingStatus"],
        schedule=boto3.client("events").describe_rule(Name=name)["State"])
    assert report["state"]=="running" and report["online"]=="Online" and report["schedule"]=="DISABLED"
    assert all(not sg["IpPermissions"] for sg in ec2.describe_security_groups(GroupIds=[g["GroupId"] for g in node["SecurityGroups"]])["SecurityGroups"])
    report["bronze"]={d:sum(map(len,validate(s3,bucket,d).values())) for d in DAYS}
    checkpoint=read("checkpoints/ec2.json")
    assert checkpoint["batch"]=="DAY3" and not checkpoint.get("owner") and not checkpoint.get("dirty")
    report["checkpoint"]=checkpoint
    def metadata(t):
        uri=urlparse(t["Parameters"]["metadata_location"])
        assert uri.netloc==bucket
        meta=read(uri.path.lstrip("/"))
        assert meta["format-version"]==2 and meta["current-snapshot-id"]>0
        return t["Name"],dict(version=2,snapshot=meta["current-snapshot-id"],location=meta["location"],commits=len(meta["snapshots"]))
    def execution(item):
        run=item["name"]
        info=read(f"audit/{run}/pass.json")
        if info["scope"]!="ec2":return None
        history=sfn.get_execution_history(executionArn=item["executionArn"],maxResults=1000)["events"]
        launch=next(e["stateExitedEventDetails"] for e in history if e.get("stateExitedEventDetails",{}).get("name")=="RunSpark")
        cmd=json.loads(launch["output"])["command"]["id"]
        r=ssm.get_command_invocation(CommandId=cmd,InstanceId=instance)
        assert r["Status"]=="Success" and r["ResponseCode"]==0
        gold=info["gold"]
        assert not gold["replay"] or not gold["changed"]
        for proof in [info["athena"],gold["tables"],gold["kpi"]]:
            q=athena.get_query_execution(QueryExecutionId=proof["id"])["QueryExecution"]
            assert q["Status"]["State"]=="SUCCEEDED" and q["EngineVersion"]["EffectiveEngineVersion"]=="Athena engine version 3"
        kpi=gold["kpi"]["values"]
        assert (int(kpi["volume"]),int(kpi["units_sold"]),float(kpi["revenue"]))==EXPECTED[info["batch"]]
        info.update(command=cmd,seconds=(item["stopDate"]-item["startDate"]).total_seconds())
        if not gold["replay"]:
            dq=read(f"audit/{run}/dq.json")
            assert dq["status"]=="PASS" and not dq["rejected"]
            info["dq"]={k:dq[k] for k in ("accepted","duplicates","rejected","source")}
        return info
    with ThreadPoolExecutor(6) as pool:
        for database,keys in [(out["database"],KEYS),(name.replace("-","_")+"_gold",GRAIN)]:
            tables=glue.get_tables(DatabaseName=database)["TableList"]
            assert {t["Name"] for t in tables}==set(keys)
            report[database]=dict(pool.map(metadata,tables))
        runs=sfn.list_executions(stateMachineArn=out["machine"],statusFilter="SUCCEEDED",maxResults=50)["executions"]
        report["runs"]=list(filter(None,pool.map(execution,reversed(runs))))
    assert [r["batch"] for r in report["runs"]][-4:]==["DAY1","DAY2","DAY3","DAY3"] or {r["batch"] for r in report["runs"]}==set(DAYS)
    assert report["runs"][-1]["gold"]["replay"]
    report["logs"]={}
    for group in ["/aws/lambda/"+name,"/aws/vendedlogs/states/"+name,"/aws-glue/"+name+"/output"]:
        streams=logs.describe_log_streams(logGroupName=group,orderBy="LastEventTime",descending=True,limit=3)["logStreams"]
        report["logs"][group]=[s["logStreamName"] for s in streams if s.get("lastEventTimestamp")]
        assert report["logs"][group]
    return report

if __name__=="__main__":
    evidence=collect()
    Path("reports/live/cloud.json").write_text(json.dumps(evidence,indent=2))
    for row in evidence["runs"]:
        print(row["run"],row["command"],row["gold"]["kpi"]["values"]["revenue"],row["gold"]["changed"])
