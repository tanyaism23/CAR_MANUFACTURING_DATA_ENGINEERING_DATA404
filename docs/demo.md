# Five-minute AutoPulse360 demonstration

## Before the judges arrive

1. From the repository root, start the private dashboard tunnel:

   ```powershell
   .\scripts\start-dashboard.ps1
   ```

   Sign in to the approved AWS SSO profile first if needed. The script checks the existing tunnel, starts SSM port forwarding when necessary, waits for Streamlit health, and opens the browser. Keep its PowerShell process open. The dashboard executes on EC2 and reads Gold tables through Athena.

2. Open AWS Console in `ap-southeast-2`. Use the links and query IDs in [the verified deployment report](../reports/deployment.md).

## Live five-minute sequence

| Time | Show | Narration |
|---|---|---|
| 0:00–0:40 | Dashboard and architecture | “AutoPulse360 takes CSV batch releases to S3, processes them with PySpark on EC2 into Iceberg v2 Silver and Gold, then serves Athena results in Streamlit. Access is private through SSM.” |
| 0:40–1:40 | Manufacturing / quality | Show 19 completed vehicles, 17 timed production orders, 17.13 manufacturing hours per unit, 62.06 average elapsed cycle hours, 4 of 19 inspected, 25% first-pass yield and 125 defects per 100 inspected. Explain that the small inspection feed is why coverage is 21.1%. |
| 1:40–2:30 | Sales | Show 15 active invoice lines, ₹22,750,000 gross, ₹691,000 discount and ₹22,059,000 net. Explain that an update changes a row, while cancellation removes it from active Gold. |
| 2:30–3:30 | Glue and S3 | In Glue Data Catalog, show `autopulse360_demo_silver_ec2` with seven Silver tables and `autopulse360_demo_gold` with exactly five dimensions and two facts. Open one table and point to its S3 Iceberg location and format version 2. |
| 3:30–4:30 | Step Functions and CloudWatch | Open the successful DAY3 replay execution. Show SSM command completion, Athena checks, reconciliation PASS, and checkpoint commit. Show the ETL stdout log stream in CloudWatch. |
| 4:30–5:00 | Idempotency and controls | Compare DAY3 and DAY3 replay in the report: final totals are unchanged and replay changed zero Gold tables. Confirm EventBridge is disabled and no inbound EC2 rules expose the dashboard. |

## Useful commands

```powershell
# Start the team dashboard (opens a browser after its health endpoint is ready)
.\scripts\start-dashboard.ps1

# Check local SSM tunnel and app health without opening another browser
.\scripts\start-dashboard.ps1 -NoBrowser

# Inspect private evidence saved by the last verified AWS run
Get-Content .\reports\deployment.md

# Run unit and regression checks locally (these do not process cloud data)
python -m pytest -q
```

The cloud processing command is `python -m scripts.run_pipeline DAY3`; it starts the existing Step Functions workflow and runs Spark on EC2. Do not replay DAY1 after the committed checkpoint. Replaying DAY3 is safe and is the demonstrated no-op case.

## AWS console links

Use the [AWS Console in Sydney](https://ap-southeast-2.console.aws.amazon.com/console/home?region=ap-southeast-2), then open the specific service links in the deployment report. A dashboard URL on the public internet is intentionally not provided. `http://localhost:8501` works only on the computer with an authenticated live SSM tunnel.

## Likely judge questions

1. **Why Iceberg?** It provides table metadata and snapshots over S3, enabling controlled keyed updates and deletes while Athena reads the catalogued tables.
2. **Why EC2 for Spark?** The account did not allow the managed Glue job path. A small SSM-managed runner executes the same PySpark application with its instance role, avoiding local Spark for production runs.
3. **What makes replay safe?** Source objects are pinned, versions are ordered deterministically, and an applied batch checkpoint makes DAY3 replay a no-op in Gold.
4. **Why are there two facts?** Production has one row per completed order and VIN; sales has one row per active invoice line. The grains and date roles differ.
5. **How do you reconcile sales?** Athena independently groups active lines by invoice date and currency and checks gross less discounts equals net.
6. **Why 125 defects per 100 vehicles?** The denominator is four inspected orders and the accepted sample contains five defects; this is a rate, not a percentage capped at 100.
7. **Why is inspection coverage only 21.1%?** The sample only includes inspection values for four of nineteen completed orders. The pipeline does not invent missing quality values.
8. **What happens to a cancellation?** It remains in Silver with its CDC delete state, while active Gold facts exclude it.
9. **Is the dashboard public?** No. Streamlit binds on the runner and is reached by authenticated SSM port forwarding. No inbound HTTP rule or public URL exists.
10. **What is not demonstrated?** The dashboard is live but private; the dataset is a small hackathon fixture; cross-table Iceberg writes are not a single transaction; automated schedules are intentionally disabled.
