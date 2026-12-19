resource "aws_glue_catalog_database" "silver" {
  name         = local.test_db
  location_uri = "s3://${local.bucket}/silver/catalog_test/"
  depends_on   = [aws_s3_bucket.lake]
}
resource "aws_glue_catalog_database" "managed" {
  count        = local.scope == "catalog_test" ? 0 : 1
  name         = local.db
  location_uri = "s3://${local.bucket}/silver/${local.scope}/"
  depends_on   = [aws_s3_bucket.lake]
}
resource "aws_athena_workgroup" "verify" {
  name = local.name
  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 10485760
    engine_version { selected_engine_version = "Athena engine version 3" }
    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake.id}/athena-results/"
      encryption_configuration { encryption_option = "SSE_S3" }
    }
  }
}
resource "aws_glue_job" "pipeline" {
  for_each          = local.scope == "catalog_test" ? toset([]) : local.jobs
  name              = "${local.name}-${replace(each.key, "_", "-")}"
  role_arn          = aws_iam_role.service["glue"].arn
  glue_version      = "5.0"
  worker_type       = "G.1X"
  number_of_workers = var.workers
  timeout           = var.job_minutes
  max_retries       = 0
  execution_property { max_concurrent_runs = 1 }
  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${local.bucket}/${aws_s3_object.scripts["${each.key}.py"].key}"
  }
  default_arguments = merge({
    "--bucket"                       = local.bucket
    "--database"                     = aws_glue_catalog_database.managed[0].name
    "--extra-py-files"               = "s3://${local.bucket}/${aws_s3_object.scripts["pipeline.zip"].key}"
    "--datalake-formats"             = "iceberg"
    "--enable-metrics"               = "true"
    "--enable-observability-metrics" = "true"
    "--custom-logGroup-prefix"       = "/aws-glue/${local.name}"
    "--conf" = join(" --conf ", [
      "spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
      "spark.sql.catalog.glue_catalog=org.apache.iceberg.spark.SparkCatalog",
      "spark.sql.catalog.glue_catalog.warehouse=s3://${local.bucket}/silver/${local.scope}/",
      "spark.sql.catalog.glue_catalog.catalog-impl=org.apache.iceberg.aws.glue.GlueCatalog",
    "spark.sql.catalog.glue_catalog.io-impl=org.apache.iceberg.aws.s3.S3FileIO"])
  }, local.redshift_args)
  depends_on = [aws_iam_role_policy.jobs, aws_cloudwatch_log_group.service]
}
