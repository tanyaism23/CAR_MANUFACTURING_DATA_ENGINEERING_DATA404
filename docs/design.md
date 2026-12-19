# AutoPulse360 design and data dictionary

> **Current deployment:** this document preserves the source contract, data model and original design rationale. The active runtime is the EC2 + PySpark + S3 Iceberg + Glue Catalog + Athena + Streamlit architecture described in [the deployed architecture](../architecture/lakehouse.md). Managed Glue ETL, Redshift and QuickSight in the original target narrative below are not part of the verified deployment.

## High-level design

![Approved design](../architecture/pro_arc.jpeg)

ABC Motors needs repeatable production, quality and invoice reporting across plants, models, dealers and transaction dates. S3 stores unchanged releases cheaply. Glue Spark can merge row-level corrections into Iceberg v2 with snapshot history, and Athena independently reads that catalog. Private Redshift Serverless hosts the seven-table star. QuickSight uses filtered SPICE datasets after reconciliation. Step Functions Standard coordinates long-running tasks. Lambda handles short controls. EventBridge stays disabled until recurring execution is authorized.

An integration configuration lets a local Spark process exercise the actual Iceberg writer using authorized Catalog and S3 APIs. Step Functions verifies the results with Athena. In this configuration the warehouse branches are unreachable and no managed ETL job runs. Separate checkpoints and databases isolate these results.

## Physical inputs

The supplied ZIP contains 11 CSVs, two batch notes and a Word brief matching the separate brief byte for byte. There is no JSON, live database, detailed inspection, FX or inventory movement feed. The source files describe test vehicles. VIN is a 17-character identifier, not a VIN checksum exercise. The [release inventory](../config/sources.json) pins ordered headers, table names, batch, row counts and SHA-256. The [profile](../reports/profile.json) shows every field, unique values, declared types, null counts, numeric summaries, rejected rows and repeats.

| Source | Rows | Key | Purpose |
|---|---:|---|---|
| calendar | 75 | date_key | Dates from 1 October to 14 December 2026 |
| vehicle_master | 20 | vin | Model code, variant, engine, fuel and year |
| model_catalog | 4 | model_code | Model name and catalog attributes |
| dealer_master | 3 | dealer_code | Dealer name, city, state and region |
| plant_master | 2 | plant_code | Plant name, city, state, country and nominal capacity |
| production_orders_cdc | 20 | production_order_id, vin | Planned and actual timestamps, work hours and units |
| dealer_sales | 13 | invoice_id, invoice_line_no | Vehicle, dealer, invoice date, amounts and currency |
| fact_production_day2/3_incremental | 3 each | order and VIN | After-images with completion date, hours and quality |
| fact_sales_day2/3_incremental | 4 each | invoice and line | After-images with corrected or cancelled amounts |

Day 1 has two empty completion timestamps and two missing actual hours for open orders. These are valid. No malformed VINs, duplicate events or unmatched reference keys were observed. Day 2 has two activations of work in progress. Day 3 removes PO00018 and INV00010. INV00008 was already cancelled on Day 2. The Day 3 note says 14 active sales but 14 + 2 inserts − 1 cancellation gives 15. INV00014 changes value only. The original notes remain unchanged.

## Low-level design

1. Boto3 checks file headers, counts and hashes before conditional PUT. Source, batch, checksum and UTC ingestion time are object metadata. The manifest is written last. On HTTP 412 the client checks the existing bytes. The bucket policy enforces TLS and conditional raw writes. Versioning helps recovery. This is application-level immutability, not regulatory Object Lock.
2. The reducer parses each raw file and maps quantity to units_sold, gross_sales_amount to gross_amount and daily_capacity_units to daily_capacity. Strings are trimmed and codes uppercased. Decimals have two places. Source wall times have no timezone indicator and are interpreted as UTC for this exercise. The Day 1 snapshot uses 1970-01-01 as an ordering sentinel only. Processing times and business dates are separate.
3. Explicit schemas use integers, dates, timestamps, booleans, strings and DECIMAL(18,2). Required keys, VIN format, planned and actual sequences, calendar fields, operations, batch ID, completion status, units, quality consistency and signed invoice arithmetic are checked. Rejects retain the original row, source, batch, reason and time. File drift fails before admission. Missing reference members are counted and mapped to dedicated unknown keys.
4. Reconstruct candidate state from the pinned prefix of batches, ordering each stream by change time and event digest. Exact repeats within one source go to quarantine. Replaying an applied event is a no-op. Conflicting versions fail. Older events cannot win. Missing UPDATE or DELETE targets fail. Silver retains deleted rows and preserves start times and standard hours. A completion date alone never creates a timestamp. Spark merges only the incoming batch versions and compares all persisted fields except the processing clock.
5. The current release fits in memory. The reference reducer, literal Spark input, collect operations and Data API staging have explicit small-data assumptions. For production volumes move reduction to distributed windows, COPY partitioned staging and compare distributed checksums. Do not lift the API size guard.
6. New columns require reviewed entries in the source contract and canonical type map, a schema version change, release hashes and tests. Spark only adds declared missing fields. Dropped or retyped columns fail. Unknown headers fail ingestion before mutation. Update the pinned expectations for a separately approved release. This demo accepts DAY1 to DAY3 only.
7. A single S3 control object uses conditional ETag updates for ownership and progression. Standard workflow retries transient errors. Failure records include the execution name. A failed Silver or Gold check cannot advance the managed checkpoint. Replay rechecks Athena and any configured warehouse without reapplying Gold. Publishing is retried separately after commit. On forced termination verify that no job or transaction remains active before an operator recovers a stale lock. Run the local Catalog test from one workstation at a time because its Spark phase precedes the workflow lock.
8. Silver validation compares source rows, operations, accepted, duplicate, late and rejected events, soft deletes and daily amounts. The Athena query independently counts seven tables, completed orders, active invoices and cents. The warehouse candidate checks every dimension reference, grain, event digest and invoice-date/currency gross, discount and net totals. The report stores monetary group arrays in the order line count, gross cents, discount cents and net cents. See [local reconciliation](../reports/reconciliation.json).
9. The Redshift Data API runs session-local staging, changed-row delete/insert using EXCEPT, a final assertion and the approved batch ledger in one [BatchExecuteStatement transaction](https://docs.aws.amazon.com/redshift-data/latest/APIReference/API_BatchExecuteStatement.html). Target DDL is idempotent and separate. The staging snapshot is complete, but identical target rows receive no writes. Retry rebuilds deterministic candidates. Only after verification does the controller publish SPICE refresh requests. Cross-dataset SPICE refresh is not atomic. A refresh failure can leave earlier approved values on one sheet. Recheck ingestion history before presenting.

## Star and mappings

[Physical types and order](../warehouse/create.sql) and [joins](../warehouse/star.sql) form the full field dictionary. All non-date surrogate keys are SHA-256 hex values over normalized natural keys. Unknown is the string 0, or integer 0 for dates. Dimensions are current-state Type 1. A later valid reference remaps the candidate on the next build. Hash collisions and orphan keys fail validation. The ops schema contains an operational ledger outside Gold.

| Target | Natural key or grain | Derivation |
|---|---|---|
| Dim_Date | full_date | Source YYYYMMDD key, day, month, quarter, year, ISO week. Three roles for start, completion and invoice |
| Dim_Vehicle | vin | Join master to catalog on model_code for model_name. Keep variant, engine, fuel and model_year |
| Dim_Plant | plant_code | Plant geography and daily_capacity |
| Dim_Dealer | dealer_code | Dealer name, region and location |
| Dim_Defect | defect_code | UNKNOWN for absent evidence, NONE for confirmed no defect, PAINT as supplied. No inferred severity |
| Fact_Production | production_order_id + vin | Completed active rows only. Vehicle, plant, two dates, primary defect, elapsed cycle, work, standard, rework, defect count, initial pass and lineage |
| Fact_Sales | invoice_id + invoice_line_no | Active lines. Associated VIN, vehicle, dealer, invoice date, signed units and INR measures, status and lineage |

A future inspection feed needs a separate Silver detail table keyed by inspection ID, a validated input adapter, and earliest-inspection outcome logic. The tested aggregation helper sums defect counts per order and VIN. Highest total count selects the primary code, breaking ties alphabetically. Joining that aggregate once avoids multiplying production. No JSON reader or fabricated inspection rows are enabled.

## KPI interpretation

[Metric SQL](../warehouse/kpi.sql) uses a configurable as-of date, default 17 December 2026. Volume sums completed units. Reported work divides hours by positive production. Cycle averages actual end minus actual start in hours for timed orders. Quality uses only inspected units. Coverage divides inspected orders by completed orders, first pass divides passes by reported flags, defects scale to 100 inspected units and rework divides by inspected units. A zero denominator yields null.

Sales sum signed units and net INR. Each line must satisfy gross less discount equals net. Returns use negative quantities, gross, discount and net. Cancellations disappear from active facts. ASP uses positive posted or corrected lines. Discounts divide total signed discount by gross. Other currencies fail until a dated FX source and conversion rule are agreed. A VIN contributes once to lead time using the latest valid positive invoice on a positive net balance and the most recent eligible completion. Aging proxy averages days since completion for unsold VINs. It cannot establish physical inventory. Historical as-of filtering uses the current corrected snapshot, not a historical reconstruction of cancellations.
