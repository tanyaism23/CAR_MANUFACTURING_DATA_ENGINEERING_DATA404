# AutoPulse360 deployed architecture

## Runtime architecture

```mermaid
flowchart LR
  subgraph Sources[Source releases]
    CSV[Day 1 full and Day 2 / Day 3 CDC CSVs]
    Uploader[Python Boto3 uploader]
  end
  CSV --> Uploader --> Bronze[(Amazon S3 Bronze<br/>versioned, append-only batch prefixes)]

  subgraph Control[Orchestration and controls - ap-southeast-2]
    EB[EventBridge<br/>DISABLED]
    SFN[AWS Step Functions Standard]
    Lambda[AWS Lambda<br/>manifest, lock, verification, checkpoint]
    SSM[AWS Systems Manager<br/>Run Command]
    CW[Amazon CloudWatch<br/>workflow, Lambda and ETL logs]
    EB -. no automatic starts .-> SFN
    SFN --> Lambda --> SSM
    Lambda --> SFN
    SFN -. logs .-> CW
    Lambda -. logs .-> CW
  end

  subgraph Runner[Private processing runner]
    EC2[EC2 t3.small<br/>Java 17 + Python + PySpark<br/>IAM instance profile; SSM-managed]
  end
  SSM --> EC2
  Bronze --> EC2
  EC2 --> Silver[(Amazon S3 Silver<br/>7 Iceberg v2 tables)]
  EC2 --> Gold[(Amazon S3 Gold<br/>5 dimensions + 2 facts<br/>Iceberg v2)]
  EC2 --> Quarantine[(S3 quarantine<br/>rejected rows + reason codes)]
  Silver --> Glue[Glue Data Catalog<br/>Silver database]
  Gold --> GlueGold[Glue Data Catalog<br/>Gold database]
  Glue --> Athena[Amazon Athena Engine 3]
  GlueGold --> Athena
  Athena --> Lambda
  Athena --> App[Streamlit dashboard<br/>on EC2]
  App -->|loopback port 8501| SSMTunnel[Authenticated SSM port-forward tunnel]
  SSMTunnel --> Browser[Team browser<br/>http://localhost:8501]
  EC2 -. stdout / stderr .-> CW
```

## Batch lifecycle

```mermaid
sequenceDiagram
  participant O as Operator
  participant S as Step Functions
  participant L as Lambda controller
  participant M as SSM Run Command
  participant E as EC2 PySpark runner
  participant D as S3 Iceberg + Glue Catalog
  participant A as Athena Engine 3
  O->>S: Start execution with batch_id
  S->>L: Validate batch and acquire conditional checkpoint lock
  L->>M: Send runner command
  M->>E: Execute Bronze-to-Silver and Silver-to-Gold
  E->>D: Validate, merge, quarantine, publish changed tables
  E-->>M: Exit status and run report
  M-->>L: Poll until command completes
  L->>A: Verify Silver, Gold table counts, joins and reconciliation
  A-->>L: Query IDs and result rows
  L->>S: Commit checkpoint only after all checks pass
  S-->>O: Successful run and evidence
```

## Deployed resources and controls

- AWS account `347116663804`, region `ap-southeast-2`.
- EC2 instance `i-0b3d1c1d3adb6284f`, type `t3.small`, encrypted 30 GiB EBS root volume, IMDSv2 required, no inbound security-group rules, Systems Manager Online.
- S3 bucket `autopulse360-demo-347116663804-ap-southeast-2-lake`; Bronze, Silver, Gold and quarantine paths are separate.
- Silver catalog database `autopulse360_demo_silver_ec2`; seven Iceberg v2 tables: calendar, dealer, model, plant, production, sales and vehicle.
- Gold catalog database `autopulse360_demo_gold`; exactly seven Iceberg v2 tables: dim_date, dim_vehicle, dim_plant, dim_dealer, dim_defect, fact_production and fact_sales.
- Existing Lambda and Step Functions state machine are integrated with SSM Run Command and Athena Engine 3 verification.
- EventBridge schedule is disabled. CloudWatch receives workflow, Lambda and EC2 Spark logs.
- Streamlit binds to the EC2 loopback interface; the team reaches it over an authenticated SSM port-forward. It is not publicly exposed.

## Operational boundaries

Silver and Gold publish per Iceberg table; there is no cross-table transaction. The Lambda controller prevents dashboard reads while a run is incomplete and advances the checkpoint only after Athena validation. Direct Athena consumers could see a partial table set during a failed multi-table write. The supplied fixture is intentionally small and fits the t3.small. Scale testing and larger-volume tuning are outside the hackathon evidence.

The diagram describes the deployed EC2/Athena path. The older `pro_arc.jpeg` remains as the original target proposal and is retained for provenance; it does not depict the deployed compute/dashboard choices.
