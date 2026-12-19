# Verified EC2 lakehouse deployment

The revised cloud pipeline is operational in ap-southeast-2. EC2 runs PySpark, S3 stores Silver and Gold Iceberg v2 tables, Athena queries the star, and Streamlit serves the dashboard. The original Silver catalog and raw CSVs remain preserved.

## Dashboard

Open http://localhost:8501 on the demonstration computer while its authenticated SSM tunnel is active. The app executes on EC2. The local computer only supplies the browser and secure tunnel. Reconnect with scripts/dashboard.ps1. This is private access, not a public website. Other viewers need authorized AWS access and their own tunnel.

Streamlit AppTest ran on EC2 against live Athena data with zero errors or exceptions. It displayed 19 completed vehicles, 15 sales, INR 22,059,000 revenue, 4/19 inspection coverage and a 61.25-day inventory aging proxy. The HTTP health endpoint returned ok. Visual browser layout inspection remains unverified.

## Infrastructure and limitations

The t3.medium launch failed with InvalidParameterCombination because it was not eligible for this account's Free Tier. The lower-cost eligible t3.small is running with a 30 GiB encrypted disk, 2 GiB swap, IMDSv2 required, no inbound security group rules, standard CPU credits, and basic monitoring. Its identifier is i-0b3d1c1d3adb6284f. The original estimate is an upper planning allowance. Actual bill and available credits have not been independently measured.

One outbound public IPv4 address supports package installation and SSM. The dashboard binds to loopback. SSM encrypts access. No NAT gateway, load balancer, additional warehouse, or recurring schedule was enabled.

The supplied dataset fits this small instance. Gold tables are replaced individually only when their candidate rows differ. There is no cross-table Iceberg transaction. A failed or running batch blocks the Streamlit dashboard through a checkpoint gate, but direct Athena readers can observe intermediate changes. Large-scale production workloads require distributed staging and stronger publication controls.

## Verification

Seven isolated EC2 Silver tables and exactly five Gold dimensions plus two facts were verified through Glue metadata as Iceberg v2. Athena verified each Gold table count, joined facts and KPI values. CloudWatch has Lambda, workflow and SSM ETL log streams. The original 17 tests and two new regression checks passed, 19 total. An EC2 quarantine probe wrote DUPLICATE_EVENT and BAD_VIN to quarantine/test-only without changing source records.

| Batch | Execution | SSM command | Revenue INR | Changed Gold tables |
|---|---|---|---:|---|
| DAY1 | DAY1-729c4006deb94081a31d5652622083a8 | 44a61ffd-ddd9-4c91-a341-6f46ced89b14 | 18478500.00 | dim_date, dim_vehicle, dim_plant, dim_dealer, dim_defect, fact_production, fact_sales |
| DAY2 | DAY2-d22b72b967124d579adde4f50a9cb14d | be5bc018-38cf-4eb7-86bf-a580945132b5 | 20376000.00 | dim_defect, fact_production, fact_sales |
| DAY3 | DAY3-57f25b40dd204c34810cee091ba3f9f7 | 02926972-3edf-44fa-af1b-bf04bee767ff | 22059000.00 | fact_production, fact_sales |
| DAY3 replay | DAY3-c0bfc95666d54a42b3a7ea0533f569d8 | baa436fc-eb52-4907-aa48-aeb2223a0484 | 22059000.00 | None |

## Athena evidence

- DAY1-729c4006deb94081a31d5652622083a8 ? Gold counts query 66f6765c-e1e4-4886-b996-cd1621bf815c, KPI query fe3484dc-0f65-400b-8677-dfafb16e0ad0
- DAY2-d22b72b967124d579adde4f50a9cb14d ? Gold counts query 4ff77106-3dc7-49be-a462-a9dc7a8d03dd, KPI query 3b20fbf6-fde0-4628-a783-ae847dbaec13
- DAY3-57f25b40dd204c34810cee091ba3f9f7 ? Gold counts query 255b7379-ff9b-421d-b1d0-f405f8b7d19b, KPI query 887ba89c-d3f2-42b8-8310-1ea0526917da
- DAY3-c0bfc95666d54a42b3a7ea0533f569d8 ? Gold counts query 942adca5-cd76-48a9-a235-e5027f71bd04, KPI query c811fc7c-669f-456b-a356-34b87635778b

## Demonstration and operations

1. Open the private dashboard and show Manufacturing, Sales, Quality and Batch audit.
2. Show the Day 3 values and inspection coverage.
3. Run python -m scripts.run_pipeline DAY3 from an authorized AWS CLI environment. The Spark computation runs on EC2.
4. Show the successful workflow and empty changed list in the audit report.
5. Run python -m scripts.cloud_evidence to refresh the independent checks.

For a fresh deployment use the pinned source contracts, scripts/runner-bootstrap.sh, scripts/deploy_runner.py and Terraform. For the existing deployment, do not rerun Day 1 against completed current-state tables. The initial full sequence ran in the isolated autopulse360_demo_silver_ec2 catalog. A fresh rehearsal requires separately reviewed isolation.

Schedules remain disabled. Stop the instance after the demo to avoid ongoing compute costs, only after active workflows finish. The dashboard is unavailable while stopped. Storage charges remain. Do not destroy infrastructure or delete source data without explicit authorization.
