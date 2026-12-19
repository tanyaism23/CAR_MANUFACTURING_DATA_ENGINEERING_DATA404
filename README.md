# AutoPulse360 ? Team Data404

The revised EC2 lakehouse is deployed and verified. Python and PySpark execute on AWS. Athena reads seven Gold Iceberg tables and Streamlit displays approved results.

Open the live dashboard at http://localhost:8501 while the authenticated SSM tunnel is active. Reconnect using scripts/dashboard.ps1. This private URL works on the computer running the tunnel. It is not publicly accessible.

The verified final totals are 19 completed orders, 15 active invoice lines and INR 22,059,000 revenue. Day 3 replay changed no Gold tables. Nineteen automated tests passed.

Read [deployment evidence and demonstration steps](reports/deployment.md), [current architecture](architecture/lakehouse.md), and [original data rules](docs/design.md). Raw data remains in data/day1 through day3. Detailed private AWS responses are in reports/live and excluded from Git and ZIP.

## Components

- ingestion provides immutable Boto3 uploads.
- etl/lakehouse.py runs both Spark transformations on EC2.
- orchestration/ec2.asl.json waits for SSM completion, then verifies Athena and commits.
- warehouse/athena.sql contains the tested KPI query.
- analytics/streamlit_app.py reads actual Gold data through Athena.
- infrastructure contains the deployed Terraform configuration and private local state.
- scripts/cloud_evidence.py independently checks AWS results.

## Commands

Run python -m scripts.run_pipeline DAY3 for an approved replay. Run python -m scripts.cloud_evidence to verify AWS. Run python -m pytest -q for regression tests with Java 17 and PySpark 3.5.6 installed.

The original Redshift, managed Glue and QuickSight implementations remain as archived alternatives. They are not part of the active EC2 architecture. The prior offline report is retained for reference.

The small EC2 runner supports this supplied sample. Gold publication uses per-table replacements and a dashboard checkpoint gate. Direct Athena readers should query only after a successful execution. See the deployment report for access, cost, cleanup and remaining limitations.
