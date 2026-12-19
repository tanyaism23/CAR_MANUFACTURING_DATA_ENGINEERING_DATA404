locals {
  services = { glue = "glue", lambda = "lambda", workflow = "states", schedule = "events" }
  catalog  = ["arn:aws:glue:${local.regional}:catalog", "arn:aws:glue:${local.regional}:database/${local.db}", "arn:aws:glue:${local.regional}:table/${local.db}/*"]
  rs_access = concat(var.full ? [
    { Effect = "Allow", Action = ["redshift-data:ExecuteStatement", "redshift-data:BatchExecuteStatement"], Resource = [aws_redshiftserverless_workgroup.gold[0].arn] },
    ] : [], var.full ? [
    { Effect = "Allow", Action = ["redshift-data:DescribeStatement", "redshift-data:GetStatementResult"], Resource = ["*"], Condition = { StringEquals = { "redshift-data:statement-owner-iam-userid" = "$${aws:userid}" } } },
    ] : [], var.full ? [
    { Effect = "Allow", Action = ["secretsmanager:GetSecretValue"], Resource = [local.secret] }
  ] : [])
}
resource "aws_iam_role" "service" {
  for_each           = local.services
  name               = "${local.name}-${each.key}"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "${each.value}.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role_policy" "jobs" {
  for_each = toset(["glue", "lambda"])
  role     = aws_iam_role.service[each.key].id
  name     = "pipeline"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat([
    { Effect = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"], Resource = [local.arn] },
    { Effect = "Allow", Action = ["s3:GetObject", "s3:GetObjectVersion"], Resource = [for p in ["bronze", "manifests", "silver", "scripts", "audit", "checkpoints", "athena-results"] : "${local.arn}/${p}/*"] },
    { Effect = "Allow", Action = ["s3:PutObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"], Resource = [for p in(each.key == "lambda" ? ["audit", "checkpoints", "athena-results"] : ["audit", "silver", "staging", "quarantine"]) : "${local.arn}/${p}/*"] },
    { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents", "logs:CreateLogGroup"], Resource = ["arn:aws:logs:${local.regional}:log-group:/${each.key == "lambda" ? "aws/lambda" : "aws-glue"}/${local.name}*"] },
    { Effect = "Allow", Action = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions", "glue:GetTableVersion"], Resource = local.catalog }
    ], each.key == "glue" ? [
    { Effect = "Allow", Action = ["glue:CreateTable", "glue:UpdateTable"], Resource = local.catalog },
    { Effect = "Allow", Action = ["s3:DeleteObject"], Resource = ["${local.arn}/silver/*"] },
    ] : [], each.key == "glue" ? [
    { Effect = "Allow", Action = ["cloudwatch:PutMetricData"], Resource = ["*"], Condition = { StringEquals = { "cloudwatch:namespace" = "Glue" } } }
    ] : [], each.key == "lambda" ? [
    { Effect = "Allow", Action = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults", "athena:GetWorkGroup"], Resource = [aws_athena_workgroup.verify.arn] }
    ] : [], local.rs_access, each.key == "lambda" && length(var.datasets) > 0 ? [
    { Effect = "Allow", Action = ["quicksight:CreateIngestion", "quicksight:DescribeIngestion"], Resource = flatten([for id in var.datasets : ["arn:aws:quicksight:${local.regional}:dataset/${id}", "arn:aws:quicksight:${local.regional}:dataset/${id}/ingestion/*"]]) }
  ] : []) })
}
resource "aws_iam_role_policy" "workflow" {
  role = aws_iam_role.service["workflow"].id
  name = "orchestrate"
  policy = jsonencode({ Version = "2012-10-17", Statement = concat(local.scope == "catalog_test" ? [] : [{ Effect = "Allow", Action = ["glue:StartJobRun", "glue:GetJobRun", "glue:GetJobRuns", "glue:BatchStopJobRun"], Resource = [for j in aws_glue_job.pipeline : j.arn] }], [
    { Effect = "Allow", Action = ["lambda:InvokeFunction"], Resource = [aws_lambda_function.control.arn] },

    { Effect = "Allow", Action = ["logs:CreateLogDelivery", "logs:GetLogDelivery", "logs:UpdateLogDelivery", "logs:DeleteLogDelivery", "logs:ListLogDeliveries", "logs:PutResourcePolicy", "logs:DescribeResourcePolicies", "logs:DescribeLogGroups"], Resource = "*" }
  ]) })
}
resource "aws_iam_role_policy" "schedule" {
  role   = aws_iam_role.service["schedule"].id
  name   = "start"
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "states:StartExecution", Resource = aws_sfn_state_machine.pipeline.arn }] })
}
