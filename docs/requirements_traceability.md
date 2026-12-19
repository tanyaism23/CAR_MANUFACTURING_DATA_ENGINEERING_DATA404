> Current deployed architecture and verified results are documented in [the EC2 deployment report](../reports/deployment.md). Earlier Redshift and QuickSight material below describes the original implementation. The running instance is t3.small.

# Requirements and evidence

Verified means the indicated scope was exercised with the supplied data. Implemented means code exists but its target service was unavailable. Local tests live in tests/test_pipeline.py, tests/test_gold.py and tests/test_deployment.py. [Test summary](../reports/tests.txt) · [Local reports](../reports/reconciliation.json) · [AWS verification](../reports/deployment.md).

| Requirement | Component | Test | Evidence and status |
|---|---|---|---|
| Sources and relationships | scripts/demo.py and config/sources.json | test_source | Verified 11 CSVs and 151 rows in reports/profile.json |
| Profiling, nulls, keys and limitations | scripts/demo.py and docs/design.md | test_source, test_inspections | Verified supplied extracts. No live DB or inspection JSON exists |
| Batch ingestion, Bronze lineage and immutability | ingestion/upload_to_s3.py and infrastructure/s3.tf | test_immutable_retry | Verified S3 manifests, file hashes, encryption and public block |
| Data cleansing, types, currency, timestamps and VINs | etl/cdc.py | test_validation, test_quarantine | Verified valid source and local negative cases |
| Duplicate detection and quarantine | etl/cdc.py and etl/bronze_to_silver.py | test_quarantine | Partially supported. Local rejects tested, no bad rows in the pinned cloud release |
| Silver, Catalog and Athena | etl/bronze_to_silver.py and scripts/catalog_test.py | test_cdc, live integration | Verified seven Iceberg v2 tables using local Spark, S3, Catalog and Athena v3 |
| Glue ETL execution | infrastructure/glue.tf | Terraform validation, CreateJob attempt | Blocked by account denial. No managed run ID |
| Initial load, incremental MERGE, deletes and late events | etl/cdc.py and etl/bronze_to_silver.py | test_cdc | Verified active totals, preserved tombstones and out-of-order local rejection |
| Idempotency, event digest, control, audit and retry | orchestration/batch_controller.py | test_lock, test_gate, test_immutable_retry, test_cdc | Verified cloud checkpoint replay and local event replay. Forced external cancellation needs lock review |
| Schema evolution | etl/contracts.py and etl/bronze_to_silver.py | test_schema | Partially supported. Explicit additive contract and DDL path, no live migration exercised |
| Gold star, 5 dimensions, 2 facts, surrogate keys and date roles | warehouse/create.sql and warehouse/star.sql | test_star, test_spark | Verified local SQL and Spark. Redshift deployment blocked |
| Unknown dimensions, conformance and backfill | etl/gold.py | test_backfill | Verified late-dealer fixture and FK checks |
| Production measures, cycle and plant/model breakdown | warehouse/kpi.sql and analytics/manufacturing.sql | test_star, test_spark | Verified work and elapsed hours locally. Seventeen timed completions |
| Quality metrics and primary defect | etl/cdc.py and warehouse/kpi.sql | test_inspections, test_star | Partially supported. Four active inspected records. Future detail aggregation tested, ingestion unavailable |
| Sales, signed returns and corrections | etl/cdc.py and warehouse/kpi.sql | test_validation, test_returns, test_star | Verified local INR metrics. Other currencies rejected |
| Lead time, resales and aging proxy | warehouse/kpi.sql | test_returns, test_star | Verified supplied sales and return fixture. Physical stock unavailable |
| Source to Silver to Gold reconciliation | etl/checks.py and etl/gold.py | test_cdc, test_star, test_quarantine | Verified daily totals in Athena and local invoice-date currency groups. Redshift verification blocked |
| Transactional warehouse staging | etl/redshift.py | test_atomic_replacement | Implemented. DuckDB exercises SQL with adapted temp DDL, not the AWS transaction or rollback |
| Orchestration and scheduling | orchestration/state_machine.asl.json and infrastructure/main.tf | test_gate, test_lock, live executions | Verified Standard workflow and Lambda in catalog_test. Schedule disabled. Full branches blocked |
| Logging, monitoring and IAM | infrastructure/cloudwatch.tf and iam.tf | scripts/verify_deployment.py | Verified project log streams and alarm configuration. No artificial alarm was fired |
| QuickSight dashboard and publication | analytics/quicksight_setup.py | test_quicksight | Blocked service. SDK request shape verified. VPC data source, user and live ingestion required |
| AWS infrastructure and delivery | infrastructure and scripts/package.py | terraform fmt, init, validate and plan | Partially supported. Applied permitted resources only. See AWS verification |
