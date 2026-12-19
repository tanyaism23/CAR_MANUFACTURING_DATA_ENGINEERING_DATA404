# Deployment and operations

## Current deployment

AutoPulse360 uses an EC2-hosted PySpark runner and Streamlit dashboard in AWS `ap-southeast-2`. It reuses the existing S3 bucket, Glue Catalog databases, Athena workgroup, Lambda controller, Step Functions state machine, Systems Manager and CloudWatch resources. See [the final verified evidence report](../reports/deployment.md) for resource links, run IDs and Athena query IDs. See [the deployed architecture](../architecture/lakehouse.md) for the current data and control flow.

The project account currently runs `i-0b3d1c1d3adb6284f` (`t3.small`), with 30 GiB encrypted storage, SSM Online, IMDSv2 required, and no inbound security group rules. The EventBridge schedule is disabled. Do not switch Terraform modes or apply saved plans from older Glue/Redshift designs against this environment.

## Secure dashboard access

Use an authenticated AWS CLI identity in account `347116663804` and install AWS CLI v2 plus the Session Manager plugin. Run from the project root:

```powershell
.\scripts\start-dashboard.ps1
```

The helper reuses a healthy tunnel or launches a hidden PowerShell process running `scripts/dashboard.ps1`, checks `/_stcore/health`, then opens `http://localhost:8501`. Keep the PowerShell window running to retain the local tunnel. Stop it with Ctrl+C in the process started by the helper, or close the hidden PowerShell process (identified from `.build/dashboard-tunnel.log`). No public URL or inbound rule is configured.

Direct command, if preferred:

```powershell
aws ssm start-session --region ap-southeast-2 --target i-0b3d1c1d3adb6284f --document-name AWS-StartPortForwardingSession --parameters 'portNumber=8501,localPortNumber=8501'
```

While it is running, open `http://localhost:8501` in a browser on the same computer.

## Run cloud processing

Submit a permitted batch using the existing workflow integration:

```powershell
python -m scripts.run_pipeline DAY3
python -m scripts.cloud_evidence
```

The local Python command is only a control-plane client. Bronze-to-Silver and Silver-to-Gold Spark transformations execute on the EC2 runner through SSM. Confirm the checkpoint and batch status before submitting. DAY3 replay is the verified idempotent demonstration. Do not replay DAY1 or clear the checkpoint in the deployed catalog. Automatic schedules must remain disabled.

## Validate and review Terraform safely

Terraform state is sensitive and remains local under `infrastructure/terraform.tfstate`; it is not part of Git or the ZIP. Use the already authenticated deployment identity, initialize the provider lock file, and review changes before any apply:

```powershell
terraform -chdir=infrastructure fmt -check
terraform -chdir=infrastructure validate
terraform -chdir=infrastructure plan '-out=../.build/review.tfplan'
terraform -chdir=infrastructure show '../.build/review.tfplan'
```

Do not apply unless the plan has no unintended replacements/deletions and the deployment owner authorizes those exact changes. Never run `destroy` as part of routine demo operations. The current handoff report distinguishes the last saved no-op plan from any fresh plan attempt.

## Stop/restart and cost

Keep the runner available during the hackathon. When the demo is over, wait for Step Functions and SSM to finish, then stop (do not terminate) the specific instance. It preserves disk, data and catalog; the root disk continues billing. Follow the safe commands in [the cost guide](ec2-athena-costs.md). After restart, wait for SSM status `Online`, then start the dashboard helper.

## Evidence and packaging

`python -m scripts.cloud_evidence` checks AWS using the configured credential chain and writes detailed responses to `reports/live/`. Keep those account-specific response dumps private. The sanitized evidence summary is `reports/deployment.md`.

Run `python -m pytest -q` for automated tests. Build the safe handoff package with `python -m scripts.package`; it includes source, sample data, tests and documentation, and excludes credentials, Terraform state, local caches, virtual environments, and private live AWS JSON. Do not push to GitHub until the repository destination is approved.
