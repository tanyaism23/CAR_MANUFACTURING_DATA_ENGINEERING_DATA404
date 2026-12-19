# AutoPulse360 cost and stop/start guide

## Deployed runner estimate

The running demo uses one Linux `t3.small` in `ap-southeast-2`, a 30 GiB gp3 encrypted root volume, and an auto-assigned public IPv4 address. The public address is only used for outbound HTTPS to AWS APIs and package endpoints. The security group has no inbound rules. There is no NAT Gateway, load balancer, managed Spark job, Redshift cluster, QuickSight subscription, or enabled schedule in the active path.

Indicative on-demand estimate in USD, using the currently published Sydney t3.small rate reported as approximately $0.0264/hour, AWS's $0.005/hour in-use public IPv4 price, and gp3's $0.08/GiB-month reference rate:

| Item | Running for 730 hours | Running 10 hours for a demo | Notes |
|---|---:|---:|---|
| EC2 t3.small | ~$19.27 | ~$0.26 | Approximate Sydney on-demand Linux price; actual rate depends on billing terms and credits |
| Public IPv4 | ~$3.65 | ~$0.05 | Billed by address-hour when associated/in use |
| 30 GiB gp3 root disk | ~$2.40/month | ~$2.40/month | Storage remains while the instance is stopped |
| S3, Glue Catalog, Athena, Step Functions, Lambda, CloudWatch | Variable | Variable | Existing resources; charges depend on stored bytes, query scans, requests and logs |
| **Runner subtotal** | **~$25.32/month** | **~$2.71 for the first demo month** | Excludes variable existing service usage, data transfer, taxes and credits |

These are planning estimates, not a bill. The t3.small regional amount comes from a third-party regional price listing; confirm the exact Linux price in AWS Pricing Calculator or Cost Explorer. AWS lists $0.005/hour per in-use public IPv4 address and publishes gp3 examples at $0.08/GB-month. Credits reduce eligible charges but do not alter resource metering. Sources: [EC2 T3 instance details](https://aws.amazon.com/ec2/instance-types/t3/), [VPC public IPv4 pricing](https://aws.amazon.com/vpc/pricing/), [EBS pricing](https://aws.amazon.com/ebs/pricing/), and a [Sydney t3.small regional listing](https://www.doit.com/compute/compute/aws/ap-southeast-2/t3.small).

## Keep the runner for the hackathon

Leave the instance running through the demonstration window. Automatic EventBridge scheduling is disabled. The live app is only reachable while the EC2 service is running and the team has an authenticated SSM tunnel.

## Stop after the hackathon

From an AWS CLI session authorized for EC2, verify the account and region before stopping the known instance. Stopping retains the EBS volume, S3 data, Glue catalog and configuration; it also stops compute charges. Do not terminate it or delete any data.

```powershell
aws sts get-caller-identity
aws ec2 describe-instances --region ap-southeast-2 --instance-ids i-0b3d1c1d3adb6284f --query 'Reservations[0].Instances[0].State.Name' --output text
aws ec2 stop-instances --region ap-southeast-2 --instance-ids i-0b3d1c1d3adb6284f
aws ec2 wait instance-stopped --region ap-southeast-2 --instance-ids i-0b3d1c1d3adb6284f
```

Confirm no workflow or SSM command is active before stopping. While stopped, EBS storage and any retained snapshots continue to incur charges. An auto-assigned public IPv4 address can change after restart; the SSM dashboard command resolves the instance ID from Terraform output and does not depend on a fixed public address.

## Restart for a later rehearsal

```powershell
aws sts get-caller-identity
aws ec2 start-instances --region ap-southeast-2 --instance-ids i-0b3d1c1d3adb6284f
aws ec2 wait instance-running --region ap-southeast-2 --instance-ids i-0b3d1c1d3adb6284f
aws ssm describe-instance-information --region ap-southeast-2 --filters Key=InstanceIds,Values=i-0b3d1c1d3adb6284f --query 'InstanceInformationList[0].PingStatus' --output text
```

Wait until SSM reports `Online`, then run `scripts\start-dashboard.ps1`. Start a pipeline only after confirming that the checkpoint is healthy and the selected batch is permitted. Never reset state or replay DAY1 in the production demo catalog.

The project SSM port-forwarding session ends by closing its PowerShell process. Keep credentials in the AWS credential chain; do not paste access keys into commands or `.env` files.
