# Bronze landing and file checks

## Scope and compatibility

Bronze stores original CSV bytes with a source, schema variant and `load_date`
in the S3 key. The current deployed lakehouse continues to use
`bronze/batch=...` and its release manifests. This work adds a separate
`bronze/source=.../schema=.../load_date=...` layout; it does not change the
existing uploader, manifests, deployed Step Functions definition, Silver
reader or live tables.

The sample release contains vehicle, production, sales, model, plant, dealer
and calendar files. It does **not** contain a separate quality-inspections
CSV. Quality fields appear in production CDC deltas, but those are not a
substitute for an inspection-detail feed. The provisional inspection schema
is ready for an agreed source; no inspection rows or additional sample data
have been fabricated.

## Layout

```text
s3://<bucket>/bronze/
  source=vehicle_master/schema=default/load_date=YYYY-MM-DD/
  source=production_orders_cdc/schema=base/load_date=YYYY-MM-DD/
  source=production_orders_cdc/schema=delta/load_date=YYYY-MM-DD/
  source=quality_inspections/schema=default/load_date=YYYY-MM-DD/
  source=dealer_sales/schema=base/load_date=YYYY-MM-DD/
  source=dealer_sales/schema=delta/load_date=YYYY-MM-DD/
  source=model_catalog/schema=default/load_date=YYYY-MM-DD/
  source=plant_master/schema=default/load_date=YYYY-MM-DD/
  source=dealer_master/schema=default/load_date=YYYY-MM-DD/
  source=calendar/schema=default/load_date=YYYY-MM-DD/
```

S3 objects are written conditionally and include a SHA-256 metadata value.
Re-uploading identical bytes is an idempotent no-op; different bytes at the
same key fail rather than replacing the original object. Date partition
projection makes a new `load_date` queryable without `MSCK REPAIR TABLE`.

## File-check component

This is the additive hand-off design. The file-check Lambda resource is
defined separately and is not connected to the active Step Functions state
machine yet.

```mermaid
flowchart LR
  Files[Source CSV files] --> Uploader[Boto3 or CLI uploader]
  Uploader --> Bronze[(S3 Bronze load_date prefixes)]
  Bronze --> Check[Bronze file-check Lambda]
  Check --> Log[(S3 file_log)]
  Bronze --> Tables[Athena raw tables]
  Tables --> Views[bronze.v_* views]
  Log --> Views
  SFN[Step Functions integration<br/>pending owner hand-off] -. invoke with load_date and run_id .-> Check
```

The active runtime remains isolated: loading these new keys alone does not
make the current Silver job consume them. Silver should read the validated
`bronze.v_*` views after its owner integrates this contract.

## Upload samples

Use an authorized AWS CLI identity and Bash with `sha256sum` available. Choose
UTC load dates that match the batch being demonstrated:

```bash
bash scripts/upload_to_bronze.sh "$BUCKET" 2026-12-15 DAY1
bash scripts/upload_to_bronze.sh "$BUCKET" 2026-12-16 DAY2
bash scripts/upload_to_bronze.sh "$BUCKET" 2026-12-17 DAY3
```

DAY1 uploads the five reference/master files plus base production and sales.
DAY2 and DAY3 upload their production and sales CDC files. The script uploads
an inspection file only if `data/dayN/quality_inspections.csv` exists; it
prints a warning otherwise. The supplied release has no such file, so two
inspection load dates cannot be demonstrated until the data owner provides
the feed.

Create the separate Athena database and raw tables using a workgroup with a
configured results location:

```bash
bash scripts/create_bronze_tables.sh "$BUCKET" autopulse_bronze "$ATHENA_WORKGROUP"
```

The raw DDL keeps all source columns as strings. Silver owns type conversion.
Production and sales each have base and delta raw tables because their CSV
headers differ; the corresponding single `v_*` view unions those formats.

## File check and run hand-off

Build the standalone Lambda archive before planning its Terraform resources:

```powershell
python -m scripts.package_file_check
terraform -chdir=infrastructure fmt -check
terraform -chdir=infrastructure validate
```

The Lambda handler accepts `load_date`, `run_id`, and an optional list of
`sources`. Pass only sources expected for that load date. For example, the
supplied DAY2 load contains production and sales deltas:

```json
{
  "load_date": "2026-12-16",
  "run_id": "bronze-day2-example",
  "sources": ["production_orders_cdc", "dealer_sales"]
}
```

It records one `PASSED` or `FAILED` row per checked file in
`autopulse_bronze.file_log`. Header drift, JSON in place of CSV, empty files,
ragged rows, blank rows and schema/path mismatches are logged with a reason.
Content failures emit a CloudWatch metric and return
`COMPLETED_WITH_FAILURES`; the Lambda does not raise just because a file is
bad. IAM, S3, or logging service failures still raise normally.

The new Lambda is intentionally not wired into the already deployed state
machine. The Step Functions owner should add it as the first task and pass the
load date, run ID and expected source list after reviewing this separate
contract. The state machine must route `COMPLETED_WITH_FAILURES` away from
Silver while still recording the check outcome. No Terraform apply or live
deployment is performed by these instructions.

## Views and reconciliation

The eight `v_*` views expose `source_file` and `load_date`. They exclude rows
whose exact S3 path lacks a `PASSED` file-log entry or has a `FAILED` entry.
The queries in
`sql/bronze/checks/received_counts.sql` compare checked file counts with
visible view counts; `cdc_received_counts.sql` reports I/U/D separately for
production and sales. `sql/bronze/profiling.sql` counts blank or invalid VINs,
duplicate business/event keys, and unmatched vehicle/model/plant/dealer/
production references.

## 90-second explanation

“Bronze keeps each source file exactly as received. We land it under a
source, schema-version and load-date path, and conditional writes plus a
checksum prevent accidental replacement. Before downstream processing, a
small Lambda checks that the file is a non-empty CSV with the exact ordered
header and consistent row widths. It writes one audit row for every checked
file. Bad files are marked FAILED with a reason and counted in CloudWatch;
they are excluded from the hand-off views instead of silently reaching
Silver. Athena reads projected load-date partitions without a repair job, and
the received-count queries reconcile visible rows against file checks. The
current production release has no standalone inspection extract, so we
preserve that gap rather than inventing quality records. This new layout is
kept separate from the deployed batch-manifest pipeline until the Step
Functions and Silver owners approve the hand-off.”
