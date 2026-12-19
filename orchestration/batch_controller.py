import json
import os
import time

import boto3
from botocore.exceptions import ClientError

from etl.cdc import require
from etl.contracts import DAYS, EXPECTED, utc
from ingestion.upload_to_s3 import get, validate


def read_control(s3, bucket, k):
    try:
        response = s3.get_object(Bucket=bucket, Key=k)
        return json.loads(response["Body"].read()), {"IfMatch": response["ETag"]}
    except ClientError as err:
        if err.response["Error"]["Code"] != "NoSuchKey":
            raise
        return {"index": -1}, {"IfNoneMatch": "*"}


def authorize(control, day, run):
    require(control.get("owner", run) == run, "BatchLocked")
    require(
        DAYS.index(day) in (control["index"], control["index"] + 1), "BatchOutOfOrder"
    )
    return DAYS.index(day) == control["index"]


def athena(db, wg, report):
    client = boto3.client("athena")
    parts = [
        f"SELECT '{t}' AS metric,count(*) AS n FROM {t}"
        for t in report["actual"]["silver_counts"]
    ]
    parts.extend(
        [
            "SELECT 'completed',count(*) FROM production WHERE NOT is_deleted AND status='COMPLETED'",
            "SELECT 'sold',count(*) FROM sales WHERE NOT is_deleted",
            "SELECT 'net',CAST(sum(net_sales_amount)*100 AS bigint) FROM sales WHERE NOT is_deleted",
        ]
    )
    q = client.start_query_execution(
        QueryString=" UNION ALL ".join(parts),
        QueryExecutionContext={"Database": db},
        WorkGroup=wg,
    )["QueryExecutionId"]
    for _ in range(50):
        info = client.get_query_execution(QueryExecutionId=q)["QueryExecution"]
        status = info["Status"]["State"]
        if status == "SUCCEEDED":
            rows = client.get_query_results(QueryExecutionId=q)["ResultSet"]["Rows"][1:]
            numbers = {
                r["Data"][0]["VarCharValue"]: int(r["Data"][1]["VarCharValue"])
                for r in rows
            }
            p, s, rev = EXPECTED[report["batch"]]
            require(
                numbers
                == dict(
                    report["actual"]["silver_counts"],
                    completed=p,
                    sold=s,
                    net=rev * 100,
                ),
                "AthenaReconciliationFailure",
            )
            return dict(
                id=q,
                engine=info["EngineVersion"]["EffectiveEngineVersion"],
                results=numbers,
            )
        if status in ("CANCELLED", "FAILED"):
            raise ValueError(
                "AthenaFailure " + q + " " + info["Status"].get("StateChangeReason", "")
            )
        time.sleep(2)
    raise TimeoutError(q)


def refresh(run):
    ids = json.loads(os.environ["DATASETS"])
    if not ids:
        return "UNCONFIGURED"
    qs = boto3.client("quicksight")
    for dataset in ids:
        args = dict(
            AwsAccountId=os.environ["ACCOUNT"], DataSetId=dataset, IngestionId=run
        )
        try:
            qs.create_ingestion(**args)
        except qs.exceptions.ResourceExistsException:
            pass
        for _ in range(30):
            status = qs.describe_ingestion(**args)["Ingestion"]["IngestionStatus"]
            if status == "COMPLETED":
                break
            require(status not in ("FAILED", "CANCELLED"), "RefreshFailure")
            time.sleep(2)
        else:
            raise TimeoutError("RefreshFailure")
    return "COMPLETED"


def handler(event, context):
    s3 = boto3.client("s3")
    bucket, scope, db, wg = [
        os.environ[x] for x in ("BUCKET", "SCOPE", "DATABASE", "WG")
    ]
    action, day, run = [event[x] for x in ("action", "batch", "run")]
    k = f"checkpoints/{scope}.json"
    control, condition = read_control(s3, bucket, k)
    prefix = f"audit/{run}"
    log = dict(
        scope=scope, action=action, batch=day, run=run, processed_at=utc(), source=db
    )

    def save(path, data, **guard):
        s3.put_object(
            Bucket=bucket,
            Key=path,
            Body=json.dumps(data, default=str).encode(),
            **guard,
        )

    if scope=="ec2" and action in ("launch","poll"):
        from orchestration.ec2_control import command
        require(control.get("owner")==run and day in DAYS,"LockLost")
        return command(event)
    if action == "start":
        replay = authorize(control, day, run)
        validate(s3, bucket, day)
        control.update(owner=run, started=str(utc()), dirty=True)
        save(k, control, **condition)
        save(prefix + "/start.json", dict(log, status="RUNNING", replay=replay))
        print(json.dumps(log, default=str))
        return {
            "batch": day,
            "run": run,
            "replay": replay,
            "full": scope == "full",
            "test": scope == "catalog_test",
            "source_run": control["source_run"]
            if replay
            else (f"integration-{day}" if scope == "catalog_test" else run),
        }
    if action == "fail":
        log.update(status="FAIL", reason=event["error"])
        save(prefix + "/failure.json", log)
        if control.get("owner") == run:
            control.pop("owner")
            save(k, control, **condition)
    elif action == "verify":
        require(control.get("owner") == run, "LockLost")
        report = json.loads(get(s3, bucket, f"audit/{event['source_run']}/dq.json"))
        require(
            report["status"] == "PASS" and report["batch"] == day,
            "ReconciliationFailure",
        )
        if scope == "catalog_test":
            require(event["source_run"] == f"integration-{day}", "Invalid test run")
        result = athena(db, wg, report)
        log.update(status="PASS", athena=result, operations=report["operations"])
        save(prefix + "/verification.json", log)
    elif action == "commit":
        if control.get("last_run") == run:
            return
        require(control.get("owner") == run, "LockLost")
        proof = json.loads(get(s3, bucket, prefix + "/verification.json"))
        require(proof["status"] == "PASS", "ReconciliationFailure")
        if scope=="ec2":
            from orchestration.ec2_control import gold_proof
            log["gold"]=gold_proof(s3,bucket,run,day,wg)
        if scope == "full":
            from etl.redshift import verify_live

            log["warehouse"] = verify_live(
                os.environ["WAREHOUSE"], os.environ["SECRET"], day
            )
        log.update(
            status="PASS", athena=proof["athena"], operations=proof["operations"]
        )
        save(prefix + "/pass.json", log)
        control.update(
            index=DAYS.index(day),
            batch=day,
            last_run=run,
            watermark=log["processed_at"],
        )
        if not event["replay"]:
            control["source_run"] = (
                f"integration-{day}" if scope == "catalog_test" else run
            )
        save(k, control, **condition)
    elif action == "finish":
        if control.get("finished") == run:
            return
        require(
            control.get("owner") == run and control.get("last_run") == run, "LockLost"
        )
        log.update(
            refresh=refresh(run) if scope == "full" else ("ATHENA_GOLD" if scope=="ec2" else "SILVER_ONLY"), status="PASS"
        )
        save(prefix + "/final.json", log)
        control.pop("owner")
        control["finished"] = run
        control["dirty"]=False
        save(k, control, **condition)
    else:
        raise ValueError("Unknown action")
    print(json.dumps(log, default=str))
    return json.loads(json.dumps(log, default=str))
