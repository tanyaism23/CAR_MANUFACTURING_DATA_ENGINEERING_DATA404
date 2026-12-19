> Current deployed architecture and verified results are documented in [the EC2 deployment report](../reports/deployment.md). Earlier Redshift and QuickSight material below describes the original implementation. The running instance is t3.small.

# EC2 and Athena alternative deployment estimate

## Proposed small deployment

Reuse the existing S3 bucket, Glue Data Catalog, Athena workgroup, Lambda, Step Functions and CloudWatch. Add one `t3.medium` instance (2 vCPU, 4 GiB), a 30 GiB gp3 encrypted root disk, an EC2 instance profile, an SSM managed instance role and security group with no inbound ports. Install Java 17, Python 3.12, the pinned PySpark dependencies and Streamlit. The instance reads input and writes Iceberg data with its instance role. Publish seven Gold Iceberg tables into the existing Athena database under a `gold_` prefix while preserving the seven Silver tables.

Use SSM Run Command for headless batch execution. Use SSM port forwarding to open the Streamlit page at `http://localhost:8501` in the operator's browser. This requires an AWS CLI Session Manager plugin and an authenticated local user session. It avoids a public IP, inbound web port and TLS certificate. A permanent public HTTPS URL would require an approved domain and TLS endpoint and is outside this estimate.

## Indicative USD costs

| Resource | Assumption | Approximate cost |
|---|---|---:|
| EC2 t3.medium | Sydney on-demand, $0.0528/hour | $0.0528/hour; $38.54 per 730-hour month |
| Public IPv4 | Outbound-only instance address for package installation and SSM, with all inbound blocked | About $5.84/month |
| gp3 volume | 30 GiB, indicative $0.096/GiB-month | About $2.88/month |
| SSM Run Command and Session Manager | Standard features | $0 service fee |
| Athena | 5 queries at 10 MiB minimum, indicative $5/TiB | About $0.00025 per refresh, plus query count |
| S3, Glue Catalog, Step Functions, Lambda and logs | Reuse existing services | Incremental usage varies |

Estimated continuously running total is about **$47.26 USD per 730-hour month**, before taxes, existing service usage, data transfer, snapshots or credits. The public IPv4 address has no inbound rules and is used only for outbound package installation and Systems Manager connectivity. Stop the instance whenever it is not being used. Stopped instances retain EBS and public IPv4 charges. A 10-hour demonstration window is about $0.61 compute and IP plus $2.88 monthly disk while retained. Actual regional rates and account credits should be confirmed in AWS Pricing Calculator before applying.

AWS Budgets reports a $1 monthly notification budget, even though the pasted deployment note says there are $100 of credits. Credits and budgets are separate. The existing budget can alert well below the estimated continuous instance cost. This estimate assumes the instance runs only during demonstration windows and is stopped between runs.

## Approved deployment

The user approved one SSM-only EC2 deployment. The updated estimate includes an outbound public IPv4 address because the existing VPC has no SSM interface endpoints. Inbound traffic remains blocked. No schedule will be enabled. A stable public URL is not included in this design. The deployment will verify SSM connectivity and Athena query permissions before processing.
