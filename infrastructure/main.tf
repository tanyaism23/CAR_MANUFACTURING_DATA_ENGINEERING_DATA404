resource "aws_lambda_function" "control" {
  function_name    = local.name
  filename         = local.bundle
  source_code_hash = filebase64sha256(local.bundle)
  role             = aws_iam_role.service["lambda"].arn
  runtime          = "python3.12"
  handler          = "orchestration.batch_controller.handler"
  timeout          = 280
  memory_size      = 256
  environment {
    variables = {
      SCOPE     = local.use_runner ? "ec2" : local.scope
      RUNNER    = local.use_runner ? aws_instance.runner[0].id : ""
      DOCUMENT  = local.use_runner ? aws_ssm_document.pipeline[0].name : ""
      ETL_LOG   = aws_cloudwatch_log_group.service["output"].name
      GOLD      = local.gold_db
      DATABASE  = local.use_runner ? "${local.test_db}_ec2" : local.db
      BUCKET    = aws_s3_bucket.lake.id
      WG        = aws_athena_workgroup.verify.name
      WAREHOUSE = var.full ? local.name : ""
      SECRET    = local.secret
      ACCOUNT   = var.account
      DATASETS  = jsonencode(var.datasets)
    }
  }
  depends_on = [aws_iam_role_policy.jobs, aws_cloudwatch_log_group.service]
}
resource "aws_sfn_state_machine" "pipeline" {
  name     = local.name
  role_arn = aws_iam_role.service["workflow"].arn
  type     = "STANDARD"
  definition = templatefile("${path.module}/../orchestration/${local.use_runner ? "ec2" : "state_machine"}.asl.json", {
    controller = aws_lambda_function.control.arn
    silver     = local.scope == "catalog_test" ? "disabled" : aws_glue_job.pipeline["bronze_to_silver"].name
    gold       = var.full ? aws_glue_job.pipeline["silver_to_gold"].name : "disabled"
  })
  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.service["states"].arn}:*"
    include_execution_data = false
    level                  = "ALL"
  }
  depends_on = [aws_iam_role_policy.workflow]
}
resource "aws_cloudwatch_event_rule" "batch" {
  name                = local.name
  schedule_expression = var.schedule
  state               = var.schedule_enabled ? "ENABLED" : "DISABLED"
}
resource "aws_cloudwatch_event_target" "batch" {
  rule       = aws_cloudwatch_event_rule.batch.name
  arn        = aws_sfn_state_machine.pipeline.arn
  role_arn   = aws_iam_role.service["schedule"].arn
  input      = jsonencode({ batch = var.scheduled_batch })
  depends_on = [aws_iam_role_policy.schedule]
}
output "bucket" { value = aws_s3_bucket.lake.id }
output "machine" { value = aws_sfn_state_machine.pipeline.arn }
output "database" { value = local.use_runner ? "${local.test_db}_ec2" : local.db }
output "scope" { value = local.use_runner ? "ec2" : local.scope }
output "jobs" { value = [for j in aws_glue_job.pipeline : j.name] }
output "warehouse" { value = var.full ? aws_redshiftserverless_workgroup.gold[0].endpoint[0].address : null }
