> Current deployed architecture and verified results are documented in [the EC2 deployment report](../reports/deployment.md). Earlier Redshift and QuickSight material below describes the original implementation. The running instance is t3.small.

# Deployment and recovery

## Prerequisites

Use PowerShell at the repository root. Use the existing AWS credential chain. Never put credentials into Terraform, .env or Git. The project uses Python 3.12, Java 17, PySpark 3.5.6, Terraform 1.7+ and AWS CLI v2. The provider lock file pins the tested version. The target account must permit the selected resources. Obtain approval for billable services and check AWS Budgets before deployment.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SPARK_LOCAL_IP = '127.0.0.1'
$env:PYSPARK_PYTHON = (Get-Command python).Source
aws sts get-caller-identity
$env:TF_VAR_account = aws sts get-caller-identity --query Account --output text
$env:TF_VAR_region = aws configure get region
$env:AWS_REGION = $env:TF_VAR_region
python -m pytest -q
python -m scripts.package
terraform -chdir=infrastructure init
terraform -chdir=infrastructure fmt -check
terraform -chdir=infrastructure validate
```

On this workstation the integration runs used the existing Python packages with PySpark under .build/site. Set the following for the installed copy instead of activating a new environment.

```powershell
$env:PYTHONPATH = (Resolve-Path .build/site).Path
$env:SPARK_HOME = (Resolve-Path .build/site/pyspark).Path
$env:SPARK_LOCAL_IP = '127.0.0.1'
```

## Select one mode

| Terraform inputs | Behavior |
|---|---|
| Defaults | Catalog integration test. Local Spark writes S3 Iceberg v2. Lambda and Athena validate through Step Functions. No managed jobs |
| catalog_test=false and full=false | One managed Glue job and Athena verification only |
| full=true | Both managed jobs, Athena, private Redshift Serverless, Redshift Data API and optional SPICE refresh |

Each mode uses an independent S3 checkpoint. The managed warehouse uses a different catalog from the integration test. Use separate Terraform state and a unique environment name for parallel installations. Keep state private, encrypted and backed up. The local state is outside version control. Review plans for deletion or replacement whenever switching configurations. Do not run destroy, change profiles or swap regional defaults mid-deployment.

```powershell
# Use the next setting only after the account permits the full stack.
# $env:TF_VAR_full = 'true'
terraform -chdir=infrastructure plan '-out=../.build/review.tfplan'
terraform -chdir=infrastructure show '../.build/review.tfplan'
# Apply only the plan you have reviewed.
terraform -chdir=infrastructure apply '../.build/review.tfplan'
$bucket = terraform -chdir=infrastructure output -raw bucket
python -m ingestion.upload_to_s3 $bucket
```

Do not apply the full mode to the current restricted account. AWS denied CreateJob and the organization policy denies Redshift and QuickSight. Only an authorized account administrator can resolve service or plan eligibility. An IAM allow cannot override an explicit deny. This project never modifies the account plan.

## Run and verify

For a fresh Catalog test use the following. The helper downloads Apache Iceberg 1.7.1 from Maven Central and checks its published SHA-512 digests. The Java SDK and Boto3 must use the same account. A warning about absent Windows Hadoop binaries is harmless for the tested S3FileIO code path.

```powershell
.\scripts\iceberg.ps1
python -m scripts.catalog_test DAY1 DAY2 DAY3 DAY3
python -m scripts.verify_deployment
```

Managed modes start the workflow directly.

```powershell
python -m scripts.run_pipeline DAY1 DAY2 DAY3 DAY3
python -m scripts.verify_deployment
```

For an existing completed install replay DAY3 only. Older batches fail the progression check. Never delete a checkpoint to force a demo. For a full reset use an isolated new environment. The verifier saves AWS response details to reports/live, which is ignored by Git. Look for successful state transitions, Athena query IDs, checkpoint, Iceberg format and active totals. In managed mode confirm the Glue run IDs in execution history and the Redshift query ID in audit/<run>/gold.json. Query the seven Gold tables with the database search path set to gold. Supply the reporting date in warehouse/kpi.sql.

## Analytics

In an authorized full deployment, register QuickSight and a user in the same region. Use a private Redshift data source reachable via a QuickSight VPC connection in the provisioned subnets and security group. Give that connection a dedicated read-only database identity with USAGE on gold and ops and SELECT on the seven tables and ops.batch_audit. Keep credentials in the service, separate from the pipeline's managed Redshift secret. Data source registration and VPC connectivity require account-specific access. Do not expose port 5439 publicly.

After an approved Gold load, use an existing private source ARN and a registered user ARN. The script creates three SPICE datasets, waits for ingestion and publishes a dashboard version. Without --publish it generates an offline definition only.

```powershell
python -m analytics.quicksight_setup
python -m analytics.quicksight_setup --publish --source $env:QS_SOURCE_ARN --owner $env:QS_USER_ARN --as-of 2026-12-17
```

Copy the printed list of dataset IDs into the Terraform datasets variable in the private deployment tfvars. Plan and apply in full mode. The next approved run will refresh SPICE. Manufacturing filters cover plant, model and completion date. Sales filters include dealer, model, region and invoice date. The audit page shows approved executions. Failed runs remain in S3 audit and CloudWatch. For changes to the reporting date regenerate the custom SQL datasets. The SDK contract has been tested locally. Account registration, visual rendering and refresh have not been verified.

## Operations and cost

- Keep schedule_enabled false until a recurring run is explicitly approved. EventBridge sends the configured batch. Missing files or manifests prevent processing. Logs are retained seven days. An execution failure alarm is visible in CloudWatch. No notification subscriber is configured.
- Review the failed state and audit/<run>/failure.json before resubmission. Correct transient configuration errors and retry the same day. A replay after a warehouse checkpoint skips mutations, reruns verification and retries publication with a fresh execution name. Never change pinned raw data in place.
- The test uses storage, requests, Athena scanning, Step Functions transitions, Lambda, logs, metrics and a CloudWatch alarm. The tiny demo should cost cents for one run before credits, excluding ongoing monitoring and storage. This is a planning estimate. Check Cost Explorer when billing data has settled. The monthly budget is a notification threshold, not a spending cap.
- For a full run budget two G.1X workers per job times elapsed hours times the regional DPU rate. Six five-minute runs would consume one DPU-hour. Redshift costs depend on active RPU time, storage and snapshots. QuickSight subscriptions can incur ongoing charges. Consult [Glue](https://aws.amazon.com/glue/pricing/), [Athena](https://aws.amazon.com/athena/pricing/), [Redshift](https://aws.amazon.com/redshift/pricing/) and [QuickSight](https://aws.amazon.com/quicksight/pricing/) before enabling.

## Cleanup only when explicitly approved

1. Confirm the current STS account, region and project outputs. Keep schedules disabled and wait for active jobs and workflows to stop. Preserve required evidence, data and private state.
2. Review only this project's dashboard, SPICE datasets and project-owned Catalog tables. Remove those assets if cleanup is approved. Leave shared data sources, subscriptions and databases untouched. For a full stack retain any required Redshift backup first.
3. The bucket intentionally refuses forced destruction. After explicit data deletion approval, empty only the exact project bucket, including all versions and delete markers in the S3 console. Immutable PUT protection does not confer deletion rights.
4. Preview and review the project destroy plan. Apply that saved plan only with explicit destruction authorization. Verify the bucket, roles, workgroup, log groups and alarm are gone. Preserve the final state backup.

```powershell
terraform -chdir=infrastructure plan -destroy '-out=../.build/cleanup.tfplan'
terraform -chdir=infrastructure show '../.build/cleanup.tfplan'
# Only after authorization
terraform -chdir=infrastructure apply '../.build/cleanup.tfplan'
```
