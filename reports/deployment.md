# AutoPulse360 verification · 19 December 2026

**Partial AWS deployment.** The permitted integration stack is live in Sydney. Python, Apache Spark and Iceberg ran on the development machine against S3 and Glue Data Catalog. The managed Glue job did not run. All five AWS validation executions passed, including a second replay after the final Lambda update.

## Deployed and checked

- Default AWS profile in ap-southeast-2. Exact caller ARN, resource ARNs, bucket name, table locations, snapshot IDs, run history and checkpoint are in the private workspace file reports/live/deployment.json. That file and raw histories are excluded from the repository archive. Regenerate with `python -m scripts.verify_deployment` in the original workspace.
- Project resources use the autopulse360-demo prefix. Terraform created the lake, service roles and scoped policies, Catalog database autopulse360_demo_silver, Athena workgroup, controller Lambda, Standard state machine, disabled EventBridge rule and target, log groups, metric filters and execution failure alarm. The final plan found no drift. A separate full preview had no destroys and was not applied.
- All four S3 public access blocks were true. AES256 encryption and versioning were enabled. Every original CSV was read back and its SHA-256, ordered headers and row count rechecked. Three pinned manifests were verified. The prefixes are bronze/batch=DAY1, DAY2 and DAY3, silver/catalog_test, manifests, audit, checkpoints, scripts and athena-results.
- Each of the seven Glue tables referenced Iceberg format-version 2 metadata with a current snapshot. Final physical counts are calendar 75, vehicle 20, model 4, plant 2, dealer 3, production 20 and sales 17. Active counts exclude one deleted order and two cancelled invoices.
- Lambda was Active. The Step Functions and Lambda log groups contained streams with recorded events. The alarm reported OK. The EventBridge rule was DISABLED. No recurring execution was activated. The checkpoint indicates DAY3 finished and contains no active owner.

## AWS evidence

All rows below are Silver-only checks in Athena engine v3. Execution durations exclude the local Spark phase. The final two rows are batch-level rechecks with no additional writes to business tables. The local reducer independently processed all seven Day 3 events again with zero changes.

| Batch | Execution name | Athena query ID | Seconds | Completed | Active sales | Net INR |
|---|---|---|---:|---:|---:|---:|
| DAY1 | DAY1-7dd1a8bcc88c4b38a4ec0be12ea40a57 | 47f13eb0-8a64-4040-b90b-8b8b73e64454 | 8.085 | 18 | 13 | 18,478,500 |
| DAY2 | DAY2-b56d4100e7024366a8e3d9a84d38f893 | 4a72b3db-3689-4fbf-87e1-d634fc6767d1 | 6.137 | 20 | 14 | 20,376,000 |
| DAY3 | DAY3-801954682f5945668aa1f36b4371f85d | 213796b0-a46a-47e1-a958-45911588a33b | 6.359 | 19 | 15 | 22,059,000 |
| DAY3 replay | DAY3-99272ac335724f7ab22a623ad33e0614 | ef56a28c-7002-48e9-9c60-3375d63abf79 | 6.088 | 19 | 15 | 22,059,000 |
| DAY3 replay | DAY3-0c511f95792143baa03807185c823be8 | acdefafc-02f9-4a84-966c-f0ee18e0ea44 | 7.568 | 19 | 15 | 22,059,000 |

## Local Gold verification

17 automated tests passed. The offline SQL and local PySpark star matched field by field. The test warehouse held 76 dates, 21 vehicles, 3 plants, 4 dealers and 3 defect members, including unknown members, with 19 production facts and 15 sales facts. The SQL staging regression used DuckDB with adapted temporary table DDL. No Redshift transaction, warehouse endpoint, database or QuickSight URL was verified.

| KPI at 17 December 2026 | Result |
|---|---:|
| Completed units | 19 |
| Work hours per unit | 17.13 |
| Mean elapsed hours across 17 timed orders | 62.06 |
| Inspection coverage | 4 of 19 (21.05%) |
| First-pass yield among inspected orders | 25% |
| Defects per 100 inspected units | 125 |
| Rework hours per inspected unit | 1.875 |
| Vehicles sold | 15 |
| Gross INR | 22,750,000 |
| Discount INR | 691,000 |
| Net INR | 22,059,000 |
| Average positive selling price INR | 1,470,600 |
| Discount rate | 3.04% |
| Mean production-to-sale days | 9.67 |
| Unsold proxy | 4 vehicles averaging 61.25 days |

## Remaining service restrictions

AWS reported an active Free account plan. The Glue CreateJob request returned AccessDeniedException at account level even though IAM simulation allowed CreateJob. GetJob confirmed that no job existed. The desired managed names are autopulse360-demo-bronze-to-silver and autopulse360-demo-silver-to-gold. The second job requires the full mode. No managed job ID is available.

Redshift Serverless ListNamespaces returned an explicit Organizations service control policy deny. IAM simulation also explicitly denied namespace and workgroup creation, provisioned cluster creation, Redshift Data API ExecuteStatement and QuickSight CreateDashboard. QuickSight DescribeAccountSubscription was denied. Subscription and user status could not be confirmed. No policy, account plan or subscription was changed. An authorized administrator must enable the services or provide an eligible account before full-mode deployment. The intended private workgroup uses database autopulse. The QuickSight JSON was validated against the SDK schema, with live source connection and publication outstanding.

The test queries each scanned less than the [Athena minimum billing size](https://aws.amazon.com/athena/pricing/). At an illustrative USD 5 per TB, five 10 MB minimum charges are about USD 0.00025 for the scans alone. Actual regional billing, credits, storage, requests, workflow, logs and monitoring charges have not been measured. Persistent resources remain in place. See [cost and cleanup](../docs/deployment.md).
