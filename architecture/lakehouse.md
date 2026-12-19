# AutoPulse360 cloud architecture

## High-level flow

```mermaid
flowchart LR
 A[Original CSV batches] --> B[S3 immutable Bronze]
 B --> C[EC2 PySpark]
 C --> D[S3 Silver Iceberg v2]
 D --> E[EC2 star transformation]
 E --> F[S3 Gold 5 dimensions and 2 facts]
 F --> G[Athena v3]
 G --> H[Streamlit on EC2]
 H --> I[Browser through authenticated SSM tunnel]
```

## Execution controls

```mermaid
flowchart TD
 A[Manual Step Functions execution] --> B[Lambda validates manifest and locks batch]
 B --> C[SSM SendCommand]
 C --> D[EC2 Spark validates and merges Silver]
 D --> E[Build and validate Gold candidates]
 E --> F[Write only changed Gold tables]
 F --> G[SSM success]
 G --> H[Lambda verifies Silver and Gold with Athena]
 H --> J[Commit checkpoint and enable dashboard reads]
 C --> K[Poll command until terminal result]
 K --> G
 D --> L[Failure audit and locked publication]
 E --> L
 H --> L
```

Existing EventBridge scheduling remains disabled. CloudWatch receives workflow, Lambda and SSM output. The existing original Silver catalog is preserved. New runs use an isolated Silver database. Source files remain unchanged.
