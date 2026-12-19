resource "aws_cloudwatch_log_group" "service" {
  for_each          = { lambda = "/aws/lambda/${local.name}", states = "/aws/vendedlogs/states/${local.name}", output = "/aws-glue/${local.name}/output", error = "/aws-glue/${local.name}/error" }
  name              = each.value
  retention_in_days = var.retention_days
}
resource "aws_cloudwatch_metric_alarm" "failed" {
  alarm_name          = "${local.name}-failure"
  namespace           = "AWS/States"
  metric_name         = "ExecutionsFailed"
  dimensions          = { StateMachineArn = aws_sfn_state_machine.pipeline.arn }
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  treat_missing_data  = "notBreaching"
}
resource "aws_cloudwatch_log_metric_filter" "quality" {
  for_each       = toset(["ReconciliationFailure", "DataQualityFailure", "RefreshFailure"])
  name           = "${local.name}-${each.key}"
  log_group_name = aws_cloudwatch_log_group.service["lambda"].name
  pattern        = "%${each.key}%"
  metric_transformation {
    name      = each.key
    namespace = local.name
    value     = "1"
  }
}
