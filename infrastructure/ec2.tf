data "aws_ami" "runner" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-*-x86_64"]
  }
  filter {
    name   = "architecture"
    values = ["x86_64"]
  }
  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_security_group" "runner" {
  count       = var.enable_ec2_runner ? 1 : 0
  name        = "${local.name}-runner"
  description = "SSM-managed AutoPulse360. No inbound access."
  vpc_id      = "vpc-0a3909bd11c6f1a28"
  egress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  tags = { Name = "${local.name}-runner" }
}

resource "aws_iam_role" "runner" {
  count              = var.enable_ec2_runner ? 1 : 0
  name               = "${local.name}-runner"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}

resource "aws_iam_role_policy_attachment" "ssm_runner" {
  count      = var.enable_ec2_runner ? 1 : 0
  role       = aws_iam_role.runner[0].name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "runner_data" {
  count = var.enable_ec2_runner ? 1 : 0
  role  = aws_iam_role.runner[0].id
  name  = "lakehouse-read-write"
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"], Resource = [local.arn] },
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = ["${local.arn}/bronze/*", "${local.arn}/manifests/*", "${local.arn}/scripts/*", "${local.arn}/checkpoints/ec2.json"] },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"], Resource = ["${local.arn}/silver/ec2/*", "${local.arn}/athena-results/*", "${local.arn}/gold/*", "${local.arn}/audit/*", "${local.arn}/quarantine/*"] },
    { Effect = "Allow", Action = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions", "glue:GetTableVersion", "glue:CreateTable", "glue:UpdateTable"], Resource = ["arn:aws:glue:${local.regional}:catalog", "arn:aws:glue:${local.regional}:database/${local.test_db}_ec2", "arn:aws:glue:${local.regional}:table/${local.test_db}_ec2/*", "arn:aws:glue:${local.regional}:database/${local.gold_db}", "arn:aws:glue:${local.regional}:table/${local.gold_db}/*"] },
    { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = ["${local.arn}/silver/ec2/*", "${local.arn}/gold/*"] },
    { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"], Resource = [aws_cloudwatch_log_group.service["output"].arn, "${aws_cloudwatch_log_group.service["output"].arn}:*"] },
    { Effect = "Allow", Action = ["athena:GetWorkGroup", "athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults"], Resource = [aws_athena_workgroup.verify.arn] }
  ] })
}

resource "aws_iam_instance_profile" "runner" {
  count = var.enable_ec2_runner ? 1 : 0
  name  = "${local.name}-runner"
  role  = aws_iam_role.runner[0].name
}

resource "aws_instance" "runner" {
  count                       = var.enable_ec2_runner ? 1 : 0
  ami                         = data.aws_ami.runner.id
  instance_type               = var.runner_instance_type
  subnet_id                   = var.runner_subnet_id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.runner[0].id]
  iam_instance_profile        = aws_iam_instance_profile.runner[0].name
  monitoring                  = false
  credit_specification { cpu_credits = "standard" }
  lifecycle { ignore_changes = [ami, user_data] }
  ebs_optimized               = true
  user_data                   = file("${path.module}/../scripts/runner-bootstrap.sh")
  user_data_replace_on_change = false
  root_block_device {
    encrypted             = true
    volume_type           = "gp3"
    volume_size           = var.runner_disk_gib
    delete_on_termination = true
  }
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }
  tags       = { Name = "${local.name}-runner", Project = "autopulse360", Team = "Data404" }
  depends_on = [aws_iam_role_policy.runner_data, aws_iam_role_policy_attachment.ssm_runner]
}

output "runner_instance_id" { value = var.enable_ec2_runner ? aws_instance.runner[0].id : null }
output "runner_public_ip" { value = var.enable_ec2_runner ? aws_instance.runner[0].public_ip : null }

locals { gold_db = replace("${local.name}_gold", "-", "_") }
resource "aws_glue_catalog_database" "lakehouse" {
  for_each     = var.enable_ec2_runner ? { ("${local.test_db}_ec2") = "silver/ec2", (local.gold_db) = "gold" } : {}
  name         = each.key
  location_uri = "s3://${local.bucket}/${each.value}/"
}
