# AutoPulse360 — Team Data404

AutoPulse360 processes automotive production and dealer sales CDC batches on AWS. Python and PySpark run on a private EC2 runner. S3 holds Bronze, Silver and Gold Apache Iceberg v2 tables. Glue Data Catalog registers the tables, Athena Engine 3 validates them, and the Streamlit dashboard reads live Gold data.

The deployment in account `347116663804`, region `ap-southeast-2`, is verified through Day 1, Day 2, Day 3 and Day 3 replay. Final totals are 19 completed production orders, 15 active sales invoice lines, and ₹22,059,000 net sales. Replaying Day 3 changed no Gold tables. The dashboard URL is private: `http://localhost:8501` while authenticated SSM port forwarding is active.

## Start the demonstration dashboard

From a PowerShell window at the project root, using an authorized AWS CLI identity and AWS CLI v2 with the Session Manager plugin installed:

```powershell
.\scripts\start-dashboard.ps1
```

The script checks the current tunnel, establishes SSM forwarding if needed, waits for the Streamlit health endpoint, and opens the browser. Leave the process running during the demo. No public web endpoint or inbound EC2 rule is configured.

## Five-minute demo and access

Follow the [five-minute demonstration guide and judge Q&A](docs/demo.md). The [deployment report](reports/deployment.md) contains AWS console links, verified resource names, batch execution IDs, Athena query IDs, counts and test evidence. Current runtime flow is in the [deployed architecture diagram](architecture/lakehouse.md). For safe instance stop/restart and cost assumptions, see the [cost guide](docs/ec2-athena-costs.md).

## Project contents

- `ingestion/`: Boto3 source upload and manifest handling.
- `etl/`: data contracts, quality checks, CDC merge and Iceberg transformations.
- `orchestration/`: Lambda controller and Step Functions definitions for the deployed SSM runner.
- `analytics/`: Streamlit dashboard and Athena SQL.
- `warehouse/`: star schema and KPI SQL.
- `infrastructure/`: Terraform for existing AWS components and private runner.
- `data/`: supplied Day 1 full files and Day 2/Day 3 CDC sample files.
- `reports/`: reconciliation, automated test output and sanitized deployment evidence.
- `tests/`: local regression suite.

## Commands

```powershell
# Regression suite (local tests; cloud processing itself runs on EC2)
python -m pytest -q

# Start the existing Step Functions integration for an approved batch
python -m scripts.run_pipeline DAY3

# Independently refresh AWS evidence (requires configured AWS credentials)
python -m scripts.cloud_evidence

# Build the safe project ZIP
python -m scripts.package
```

The runner executes Spark transformations; the local `run_pipeline` module submits and monitors the cloud workflow. Day 3 replay is the verified idempotency case. Do not replay Day 1 against the deployed committed catalog or clear its checkpoint.

## Security and repository handoff

Use the AWS credential chain or IAM Identity Center; never commit keys, local `.env` files, Terraform state, plans, or private AWS response dumps. `.gitignore` excludes these materials and `.env.example` documents non-secret configuration names. `AutoPulse360.zip` is a distributable source/data/docs package; it excludes credentials, private live AWS JSON, state, caches, virtual environments and local dependency bundles.

No repository destination has been approved, so there is no GitHub push configured or performed. Automatic schedules remain disabled. Keep the current EC2 instance running for the hackathon demo and use the stop guide afterward to reduce compute charges.

## Verified deployment and known limits

The final report records seven Silver and exactly seven Gold Iceberg v2 tables, four successful orchestrated batch executions, Athena Engine 3 reconciliation, 19 passing automated tests and a live dashboard health check. The dashboard is private and requires SSM access. The source is a small demo fixture; multi-table Iceberg publication is not atomic. See the report for details and Terraform revalidation constraints.
