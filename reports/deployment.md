# AutoPulse360 final deployment and verification report

**Evidence timestamp:** 19 December 2026, AWS verification captured at approximately 08:54 UTC. The full machine-readable AWS response is in `reports/live/cloud.json` on the deployment workstation and is excluded from Git and the release ZIP because it includes account/resource identifiers. The human-readable evidence below is safe to share with the project team.

## Status

The active pipeline is deployed in AWS account `347116663804`, region `ap-southeast-2`. EC2 runs Python, Java 17, PySpark and Iceberg processing; S3 stores Bronze, Silver and Gold; Glue catalogs Iceberg tables; Athena Engine 3 validates them; Step Functions invokes the existing Lambda controller and SSM Run Command; and Streamlit reads live Gold data through Athena. The scheduled EventBridge rule remains disabled.

The instance remains `running` and Systems Manager reports it `Online`. It is a `t3.small` with encrypted 30 GiB gp3 storage, IMDSv2 required and no inbound security-group rules. Instance ID: `i-0b3d1c1d3adb6284f`. The dashboard is **private**, accessed at `http://localhost:8501` through a local SSM port-forward. It is not a public URL.

## Live dashboard check

The existing SSM tunnel and service were checked during final handoff: `GET http://127.0.0.1:8501/_stcore/health` returned HTTP 200 and body `ok`; TCP port 8501 was listening on loopback. The Streamlit AppTest on EC2 previously completed with zero errors/exceptions and 17 live metrics. A visual browser layout review was not recorded.

For the team startup helper, from the project root run:

```powershell
.\scripts\start-dashboard.ps1
```

It reuses a healthy open tunnel, otherwise launches the existing SSM script, polls the Streamlit health endpoint and opens the browser. Keep the PowerShell session alive. For the direct command without the helper:

```powershell
aws ssm start-session --region ap-southeast-2 --target i-0b3d1c1d3adb6284f --document-name AWS-StartPortForwardingSession --parameters 'portNumber=8501,localPortNumber=8501'
```

Then open `http://localhost:8501`.

## AWS resources and service evidence

| Service | Verified resource / outcome | Console |
|---|---|---|
| EC2 | `i-0b3d1c1d3adb6284f`, `t3.small`, running | [Instance](https://ap-southeast-2.console.aws.amazon.com/ec2/home?region=ap-southeast-2#Instances:instanceId=i-0b3d1c1d3adb6284f) |
| S3 | `autopulse360-demo-347116663804-ap-southeast-2-lake`; Day 1 137 source records, Day 2 7, Day 3 7 | [Bucket](https://s3.console.aws.amazon.com/s3/buckets/autopulse360-demo-347116663804-ap-southeast-2-lake?region=ap-southeast-2) |
| Glue Data Catalog | Silver DB `autopulse360_demo_silver_ec2` (7 tables); Gold DB `autopulse360_demo_gold` (7 tables); all checked as Iceberg v2 | [Glue databases](https://ap-southeast-2.console.aws.amazon.com/glue/home?region=ap-southeast-2#/v2/data-catalog/databases) |
| Athena | Engine 3 queries verified table counts, joins and KPI/reconciliation for each run | [Athena query editor](https://ap-southeast-2.console.aws.amazon.com/athena/home?region=ap-southeast-2#/query-editor) |
| Lambda | `autopulse360-demo`, controller and commit/checkpoint verification | [Function](https://ap-southeast-2.console.aws.amazon.com/lambda/home?region=ap-southeast-2#/functions/autopulse360-demo) |
| Step Functions | `autopulse360-demo`, successful Day 1 → Day 2 → Day 3 → replay executions | [State machine list](https://ap-southeast-2.console.aws.amazon.com/states/home?region=ap-southeast-2#/statemachines) |
| SSM | Runner Online; Run Command executed each batch; port-forward uses Session Manager | [Managed instances](https://ap-southeast-2.console.aws.amazon.com/systems-manager/managed-instances?region=ap-southeast-2) |
| CloudWatch | Lambda log streams, Step Functions execution logs and Spark stdout/stderr streams exist | [Log groups](https://ap-southeast-2.console.aws.amazon.com/cloudwatch/home?region=ap-southeast-2#logsV2:log-groups) |

CloudWatch groups recorded in the evidence are `/aws/lambda/autopulse360-demo`, `/aws/vendedlogs/states/autopulse360-demo` and `/aws-glue/autopulse360-demo/output`. The ETL stdout/stderr stream names include each SSM command ID and instance ID. The exact Athena query execution IDs are listed below.

## Table verification

Seven Silver Iceberg v2 tables are registered: `calendar`, `dealer`, `model`, `plant`, `production`, `sales`, `vehicle`.

Exactly seven Gold Iceberg v2 tables are registered under `autopulse360_demo_gold`:

| Gold table | Final Athena rows |
|---|---:|
| `dim_date` | 76 |
| `dim_vehicle` | 21 |
| `dim_plant` | 3 |
| `dim_dealer` | 4 |
| `dim_defect` | 3 |
| `fact_production` | 19 |
| `fact_sales` | 15 |

All seven were queried via Athena Engine 3 and fact joins reconciled. Their Iceberg format version was recorded as 2 in the live evidence. Example final S3 locations are `s3://autopulse360-demo-347116663804-ap-southeast-2-lake/gold/dim_date` and the corresponding `gold/<table>` prefixes.

## Batch, reconciliation and replay evidence

| Batch | Step Functions execution | SSM command ID | Active completed production | Active sales lines | Net INR | Gold tables changed |
|---|---|---|---:|---:|---:|---|
| DAY1 | `DAY1-729c4006deb94081a31d5652622083a8` | `44a61ffd-ddd9-4c91-a341-6f46ced89b14` | 18 | 13 | 18,478,500 | All five dimensions and both facts |
| DAY2 | `DAY2-d22b72b967124d579adde4f50a9cb14d` | `be5bc018-38cf-4eb7-86bf-a580945132b5` | 20 | 14 | 20,376,000 | `dim_defect`, both facts |
| DAY3 | `DAY3-57f25b40dd204c34810cee091ba3f9f7` | `02926972-3edf-44fa-af1b-bf04bee767ff` | 19 | 15 | 22,059,000 | Both facts |
| DAY3 replay | `DAY3-c0bfc95666d54a42b3a7ea0533f569d8` | `baa436fc-eb52-4907-aa48-aeb2223a0484` | 19 | 15 | 22,059,000 | None; idempotent no-op |

Each Step Functions execution passed, each SSM command completed, the Athena table-count and KPI queries passed, and the checkpoint ended at DAY3 with `dirty=false`. Day 3 was replayed in the same controlled run sequence after commit; all seven table counts and KPI totals were unchanged and the changed-table list was empty. Reconciliation was against active order/VIN and invoice-line grains; sales gross less discount equaled net by invoice date and currency. Record source counts were 137, 7, 7; the three initial batches each reported zero rejected rows and zero duplicates. A separate test-only quarantine probe on EC2 successfully produced `DUPLICATE_EVENT` and `BAD_VIN` reasons under `quarantine/test-only/` without mutating source rows.

Athena Engine 3 evidence IDs:

| Batch | Gold count/join query | KPI query |
|---|---|---|
| DAY1 | `66f6765c-e1e4-4886-b996-cd1621bf815c` | `fe3484dc-0f65-400b-8677-dfafb16e0ad0` |
| DAY2 | `4ff77106-3dc7-49be-a462-a9dc7a8d03dd` | `3b20fbf6-fde0-4628-a783-ae847dbaec13` |
| DAY3 | `255b7379-ff9b-421d-b1d0-f405f8b7d19b` | `887ba89c-d3f2-42b8-8310-1ea0526917da` |
| DAY3 replay | `942adca5-cd76-48a9-a235-e5027f71bd04` | `c811fc7c-669f-456b-a356-34b87635778b` |

## Automated checks

- `python -m pytest -q`: **19 passed** in 14.04 seconds (recorded in `reports/tests.txt`).
- Streamlit AppTest against the live EC2/Athena data: passed, zero errors and zero exceptions; 17 live metrics loaded.
- Live health endpoint during final handoff: **HTTP 200, `ok`**.
- Cloud deployment evidence verifier: passed for the four executions, checkpoints, Silver/Gold Iceberg v2 metadata, table counts, joins, Athena KPIs, schedule state and log-stream presence.

## Terraform handoff check and current blocker

The most recent saved Terraform plan output is `.build/completed-plan.txt`, timestamped 19 December 2026 at 14:28 on the deployment workstation. It says **No changes** and indicates zero additions, zero changes, zero destructions. That saved plan was generated after the project configuration/state were reconciled and contains no destructive actions.

A fresh `terraform validate` and plan could not be run in this final handoff session: invoking the installed Terraform executable fails at Windows process launch with **`Access is denied`**; the current AWS CLI credential check fails with **`NoCredentials: Unable to locate credentials`**. Thus the saved no-op plan and prior validation are available, but a newly refreshed plan/state is not independently confirmed today. No Terraform apply or AWS mutation was attempted in this handoff.

## Cost controls and limitations

- Keep `autopulse360-demo` EventBridge rule `DISABLED`; the live evidence records this state.
- The active architecture has no public inbound access. Port 8501 is reached only with authenticated SSM port forwarding.
- Keep the EC2 runner available through the hackathon demo. After the event, use [the stop/restart guide](../docs/ec2-athena-costs.md); stop the instance rather than terminate it, retain the data/catalog, and understand EBS storage charges continue while stopped.
- The supplied dataset is a small hackathon fixture. Multi-table Iceberg publication is not atomic and un-gated direct Athena readers can see intermediate changes during a failed multi-table update.
- No public dashboard URL, public TLS endpoint, enabled schedule, managed Glue ETL job, Redshift warehouse or QuickSight dashboard is part of the verified active deployment.

## GitHub and package handoff

The repository has `.gitignore` and `.env.example`; Terraform state, variables, credentials, local runtime artifacts, and private `reports/live/` evidence are excluded. No GitHub destination was provided and no remote push was performed. The final safe handoff ZIP is `AutoPulse360.zip` at the repository root. Rebuild it with `python -m scripts.package` after approved edits.

See [architecture](../architecture/lakehouse.md), [five-minute demo and judge Q&A](../docs/demo.md), [cost and stop/restart guide](../docs/ec2-athena-costs.md), and [deployment operation notes](../docs/deployment.md).
