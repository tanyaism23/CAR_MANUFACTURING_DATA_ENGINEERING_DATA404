variable "region" { type = string }
variable "account" { type = string }
variable "project" { default = "autopulse360" }
variable "environment" { default = "demo" }
variable "catalog_test" { default = true }
variable "full" { default = false }
variable "retention_days" { default = 7 }
variable "workers" { default = 2 }
variable "job_minutes" { default = 10 }
variable "rpu" { default = 8 }
variable "schedule" { default = "cron(0 5 * * ? *)" }
variable "scheduled_batch" { default = "DAY1" }
variable "schedule_enabled" { default = false }
variable "bucket_suffix" { default = "lake" }
variable "datasets" {
  type    = list(string)
  default = []
}
variable "enable_ec2_runner" {
  type    = bool
  default = true
}
variable "runner_instance_type" {
  type    = string
  default = "t3.small"
}
variable "runner_disk_gib" {
  type    = number
  default = 30
}
variable "runner_subnet_id" {
  type    = string
  default = "subnet-093fa8e91153c1582"
}
locals {
  name      = "${var.project}-${var.environment}"
  scope     = var.full ? "full" : (var.catalog_test ? "catalog_test" : "silver")
  test_db   = replace("${local.name}_silver", "-", "_")
  db        = local.scope == "catalog_test" ? local.test_db : replace("${local.name}_${var.full ? "full" : "managed"}", "-", "_")
  bucket    = "${local.name}-${var.account}-${var.region}-${var.bucket_suffix}"
  arn       = "arn:aws:s3:::${local.bucket}"
  regional  = "${var.region}:${var.account}"
  jobs      = var.full ? toset(["bronze_to_silver", "silver_to_gold"]) : toset(["bronze_to_silver"])
  bundle    = "${path.module}/../.build/pipeline.zip"
  artifacts = merge({ "pipeline.zip" = local.bundle }, { for job in local.jobs : "${job}.py" => "${path.module}/../etl/${job}.py" })
}
