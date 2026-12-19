locals {
  file_check_bundle = "${path.module}/../.build/file_check.zip"
}

resource "aws_iam_role" "bronze_file_check" {
  name = "${local.name}-bronze-file-check"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "bronze_file_check" {
  name = "bronze-file-check"
  role = aws_iam_role.bronze_file_check.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = [local.arn]
        Condition = {
          StringLike = {
            "s3:prefix" = ["bronze/*"]
          }
        }
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = ["${local.arn}/bronze/*"]
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = ["${local.arn}/audit/file_log/*"]
      },
      {
        Effect   = "Allow"
        Action   = ["cloudwatch:PutMetricData"]
        Resource = ["*"]
        Condition = {
          StringEquals = {
            "cloudwatch:namespace" = "AutoPulse360/Bronze"
          }
        }
      },
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Resource = ["${aws_cloudwatch_log_group.bronze_file_check.arn}:*"]
      }
    ]
  })
}

resource "aws_cloudwatch_log_group" "bronze_file_check" {
  name              = "/aws/lambda/${local.name}-bronze-file-check"
  retention_in_days = var.retention_days
}

resource "aws_lambda_function" "bronze_file_check" {
  function_name    = "${local.name}-bronze-file-check"
  filename         = local.file_check_bundle
  source_code_hash = filebase64sha256(local.file_check_bundle)
  role             = aws_iam_role.bronze_file_check.arn
  runtime          = "python3.12"
  handler          = "pipeline.file_check.handler.handler"
  timeout          = 120
  memory_size      = 256

  environment {
    variables = {
      BUCKET           = aws_s3_bucket.lake.id
      METRIC_NAMESPACE = "AutoPulse360/Bronze"
    }
  }

  depends_on = [
    aws_iam_role_policy.bronze_file_check,
    aws_cloudwatch_log_group.bronze_file_check
  ]
}

resource "aws_cloudwatch_metric_alarm" "bronze_file_failures" {
  alarm_name          = "${local.name}-bronze-file-failures"
  namespace           = "AutoPulse360/Bronze"
  metric_name         = "BronzeFileFailures"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  period              = 60
  statistic           = "Sum"
  threshold           = 0
  treat_missing_data  = "notBreaching"
}

output "bronze_file_check_lambda_arn" {
  value = aws_lambda_function.bronze_file_check.arn
}
