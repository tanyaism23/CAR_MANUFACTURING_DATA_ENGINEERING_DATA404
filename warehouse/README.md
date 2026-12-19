# Gold Layer

The Gold model contains five dimensions and two facts. Its query definitions live in `star.sql`; `kpi.sql` defines derived reporting measures, and `create.sql` documents the Redshift schema used by the optional warehouse publishing path.

## Tables and grain

- `dim_date`: one row per `date_key`; supports start, completion, and invoice dates.
- `dim_vehicle`: one row per VIN, enriched with model attributes.
- `dim_plant`: one row per plant code.
- `dim_dealer`: one row per dealer code.
- `dim_defect`: one row per defect code, including explicit unknown and no-defect members.
- `fact_production`: one row per production order and VIN, for active completed orders.
- `fact_sales`: one row per invoice and invoice line, for active sales lines.

Dimensions use SHA-256 surrogate keys where the source key is not already a date key. Unknown references map to `0`. Fact rows retain event and batch lineage, and date keys link to the corresponding dimension roles.

## Build and validation

`etl/gold.py` loads the shared SQL and checks the exact table set, unique grains, unknown dimension members, fact lineage, foreign keys, and sales reconciliation. The EC2 Iceberg runtime in `etl/lakehouse.py` writes the seven Gold tables to S3 and verifies replay behavior. The same SQL also supports the local DuckDB regression harness in `tests/test_gold.py`. The Redshift publisher is a separate optional path; its DDL is in `create.sql`.
