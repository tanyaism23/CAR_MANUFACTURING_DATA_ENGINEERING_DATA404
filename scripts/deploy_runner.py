"""Ship only selected project sources and data fixtures to the managed node."""
import hashlib, json, subprocess, time
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import boto3
from scripts.run_pipeline import outputs

def send(out,commands):
    client=boto3.client("ssm")
    instance=out["runner_instance_id"]
    cmd=client.send_command(InstanceIds=[instance], DocumentName="AWS-RunShellScript",
        Parameters={"commands":[commands]})["Command"]["CommandId"]
    print(cmd,flush=True)
    for _ in range(120):
        time.sleep(2)
        try:
            res=client.get_command_invocation(CommandId=cmd,InstanceId=instance)
        except client.exceptions.InvocationDoesNotExist:
            continue
        if res["Status"] in ["InProgress","Delayed","Pending"]:
            continue
        print(res["StandardOutputContent"][-2000:],res["StandardErrorContent"][-1000:])
        if res["Status"]!="Success":
            raise RuntimeError(res["Status"])
        return
    raise TimeoutError(cmd)

def deploy():
    out=outputs()
    region=boto3.Session().region_name
    bucket=out["bucket"]
    name=out["machine"].split(":")[-1]
    path=Path(".build/worker.zip")
    with ZipFile(path,"w",ZIP_DEFLATED) as z:
        for folder in ("etl","warehouse","ingestion","analytics","config","orchestration","tests","scripts","data"):
            for p in Path(folder).rglob("*"):
                if p.suffix in (".py",".sql",".json",".sh",".csv",".service"):
                    z.writestr(p.as_posix(),p.read_bytes() if p.suffix==".csv" else p.read_text(encoding="utf-8").encode())
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    key=f"scripts/runner-{digest}.zip"
    boto3.client("s3").upload_file(str(path),bucket,key)
    send(out,f"""set -eu
cd /opt/autopulse360
aws s3 cp s3://{bucket}/{key} worker.zip --region {region}
echo '{digest}  worker.zip' | sha256sum -c -
unzip -oq worker.zip -d app
find app -type f -exec chmod 644 {{}} +
cat >runtime.env <<'ENV'
AWS_REGION={region}
AWS_DEFAULT_REGION={region}
BUCKET={bucket}
DATABASE={name.replace('-','_')}_silver_ec2
GOLD={name.replace('-','_')}_gold
WG={name}
SPARK_LOCAL_IP=127.0.0.1
PATH=/opt/autopulse360/venv/bin:/usr/local/bin:/usr/bin:/bin
ENV
touch etl.lock
chown ec2-user etl.lock
install -d -o ec2-user -g ec2-user /opt/autopulse360/app/spark-warehouse
if test -e app/analytics/pulse.service; then
 install -m 644 app/analytics/pulse.service /etc/systemd/system/pulse.service
 systemctl daemon-reload
 systemctl enable pulse
 systemctl restart pulse
fi
tail -4 /var/log/autopulse360-bootstrap.log | cut -c1-160
ls -lh *.jar || true""")

if __name__=="__main__":
    deploy()
