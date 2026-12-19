locals {
  use_runner = var.enable_ec2_runner && local.scope == "catalog_test"
}
resource "aws_ssm_document" "pipeline" {
  count         = local.use_runner ? 1 : 0
  name          = "${local.name}-spark"
  document_type = "Command"
  content = jsonencode({
    schemaVersion = "2.2", description = "Run one validated AutoPulse360 release"
    parameters    = { Batch = { type = "String", allowedValues = ["DAY1", "DAY2", "DAY3"] }, Run = { type = "String", allowedPattern = "^[A-Za-z0-9_-]{1,80}$" } }
    mainSteps     = [{ action = "aws:runShellScript", name = "Spark", inputs = { timeoutSeconds = "1200", runCommand = ["runuser -u ec2-user -- bash /opt/autopulse360/app/scripts/runner.sh '{{ Batch }}' '{{ Run }}'"] } }]
  })
}
resource "aws_iam_role_policy" "ec2_control" {
  count = local.use_runner ? 1 : 0
  role  = aws_iam_role.service["lambda"].id
  name  = "ec2-control"
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["ssm:SendCommand"], Resource = [aws_ssm_document.pipeline[0].arn, aws_instance.runner[0].arn] },
    { Effect = "Allow", Action = ["ssm:GetCommandInvocation"], Resource = "*" },
    { Effect = "Allow", Action = ["s3:GetObject"], Resource = ["${local.arn}/gold/*"] },
    { Effect = "Allow", Action = ["glue:GetDatabase", "glue:GetTable", "glue:GetTables", "glue:GetPartitions", "glue:GetTableVersion"], Resource = concat(["arn:aws:glue:${local.regional}:catalog"], flatten([for db in keys(aws_glue_catalog_database.lakehouse) : ["arn:aws:glue:${local.regional}:database/${db}", "arn:aws:glue:${local.regional}:table/${db}/*"]])) }
  ] })
}
