resource "aws_vpc" "gold" {
  count                = var.full ? 1 : 0
  cidr_block           = "10.81.0.0/16"
  enable_dns_hostnames = true
  tags                 = { Name = local.name }
}
data "aws_availability_zones" "available" {
  count = var.full ? 1 : 0
  state = "available"
}
resource "aws_subnet" "gold" {
  count             = var.full ? 3 : 0
  vpc_id            = aws_vpc.gold[0].id
  cidr_block        = cidrsubnet(aws_vpc.gold[0].cidr_block, 8, count.index)
  availability_zone = data.aws_availability_zones.available[0].names[count.index]
}
resource "aws_security_group" "gold" {
  count  = var.full ? 1 : 0
  vpc_id = aws_vpc.gold[0].id
  name   = local.name
  ingress {
    protocol  = "tcp"
    from_port = 5439
    to_port   = 5439
    self      = true
  }
  egress {
    protocol  = "-1"
    from_port = 0
    to_port   = 0
    self      = true
  }
}
resource "aws_redshiftserverless_namespace" "gold" {
  count                 = var.full ? 1 : 0
  namespace_name        = local.name
  db_name               = "autopulse"
  admin_username        = "pulseowner"
  manage_admin_password = true
}
resource "aws_redshiftserverless_workgroup" "gold" {
  count               = var.full ? 1 : 0
  namespace_name      = aws_redshiftserverless_namespace.gold[0].namespace_name
  workgroup_name      = local.name
  base_capacity       = var.rpu
  max_capacity        = var.rpu
  publicly_accessible = false
  subnet_ids          = aws_subnet.gold[*].id
  security_group_ids  = aws_security_group.gold[*].id
}
locals {
  secret        = var.full ? aws_redshiftserverless_namespace.gold[0].admin_password_secret_arn : ""
  redshift_args = var.full ? { "--warehouse" = aws_redshiftserverless_workgroup.gold[0].workgroup_name, "--secret" = local.secret } : {}
}
