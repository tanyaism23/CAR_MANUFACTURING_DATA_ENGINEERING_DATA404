# AutoPulse360

**ABC Motors · Team Data404**  
A batch data engineering project for manufacturing and dealer sales. It answers how many vehicles were completed and sold, how much revenue remained after corrections, and how much inspection evidence is actually available.

[Offline scorecard](reports/AutoPulse360.html) · [AWS verification](reports/deployment.md) · [Demo and judge questions](docs/demo.md) · [Deployment and cleanup](docs/deployment.md) · [Traceability](docs/requirements_traceability.md)

## Release status

The 11 supplied CSVs are preserved in S3. Local PySpark executed the Iceberg writer with the AWS Glue Data Catalog. AWS Step Functions, Lambda and Athena engine v3 verified the three batches and replay. The five dimensions and two facts passed local PySpark and SQL tests. AWS denied managed Glue job creation. Redshift and QuickSight are blocked by policy. No live Gold warehouse or dashboard is claimed.

![Approved AutoPulse360 architecture](architecture/pro_arc.jpeg)

## What changed

| Processing batch | Input rows | Completed orders | Active sales lines | Net INR |
|---|---:|---:|---:|---:|
| Day 1 baseline | 137 | 18 | 13 | 18,478,500 |
| Day 2 corrections | 7 | 20 | 14 | 20,376,000 |
| Day 3 corrections | 7 | 19 | 15 | 22,059,000 |
| Day 3 replay | 7 repeated | 19 | 15 | 22,059,000 |

Day 3 has 15 active invoice lines. The source note says 14 but its events are two inserts, one update and one cancellation. No source records were altered. Missing quality data stays unknown. Only 4 of 19 completed vehicles have inspections, and 17 have complete cycle timestamps.

## Demo on this workstation

Run from the repository root using PowerShell. The included source and reports require no account credentials for offline use. Open reports/AutoPulse360.html in a browser to switch between days.

```powershell
$env:PYTHONPATH = (Resolve-Path .build/site).Path
$env:SPARK_HOME = (Resolve-Path .build/site/pyspark).Path
$env:SPARK_LOCAL_IP = '127.0.0.1'
python -m pytest -q
python -m scripts.demo --as-of 2026-12-17
python -m scripts.scorecard
```

For a fresh clone or ZIP extraction install Java 17 and Python 3.12, create an environment and run `python -m pip install -r requirements.txt`. Omit the first two workstation-specific environment lines. The [deployment guide](docs/deployment.md) covers AWS CLI v2, Terraform, package creation, authorization, cost estimates, initial upload, managed and integration modes, dashboard access and cleanup.

To repeat the already deployed AWS checks in the original workspace with its private state and authorized profile, use the commands below. These incur AWS usage. The replay validates Silver without rerunning Spark or duplicating changes.

```powershell
python -m scripts.run_pipeline DAY3
python -m scripts.verify_deployment
```

## Repository guide

| Folder | Contents |
|---|---|
| architecture, config, data | Original diagram, pinned release contracts, raw files and both batch notes |
| ingestion | Boto3 conditional uploads and read-back verification |
| etl | Typed business rules, event reducer, Spark Iceberg MERGE, star joins and Redshift publishing |
| warehouse | DDL, conformed transformations and KPI SQL |
| infrastructure, orchestration | Terraform, ASL definition and Lambda checkpoint controller |
| analytics | Three-sheet QuickSight generator, custom SQL and offline scorecard template |
| scripts | Packaging, demo, workflow generation, Catalog test, execution and evidence collection |
| tests, .github | Local regression suite and credential-free CI configuration |
| reports, docs | Profile, reconciliation, design, mapping, runbook, limitations and demonstration material |

## Design choices

S3 keeps replayable bytes. Iceberg supports updates and deletes while preserving snapshots. Athena independently verifies current Silver data. Redshift is the intended transactional analytical warehouse, with SPICE publication after validation. Only the local regression harness uses DuckDB. The single source of star joins is warehouse/star.sql. It implements deterministic keys, unknown members and a role-playing date dimension.

The [design and dictionary](docs/design.md) describes validation, operations, dates, currency, lineage, rejected rows, schema changes and all KPI denominators. Net sales subtract discounts from gross. Work hours and elapsed cycle time are separate. Quality rates use inspected vehicles only. Lead time counts each eligible sold VIN once and unsold aging is a proxy. Financial reconciliation groups gross, discount and net by invoice date and currency. Keep the disabled schedule off until recurring use is approved.

No secrets, Terraform state, dependency caches or live identity reports belong in Git. This repository has local commits only.
