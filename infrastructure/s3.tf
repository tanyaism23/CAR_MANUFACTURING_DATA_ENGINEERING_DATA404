resource "aws_s3_bucket" "lake" {
  bucket        = local.bucket
  force_destroy = false
}
resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}
resource "aws_s3_bucket_versioning" "lake" {
  bucket = aws_s3_bucket.lake.id
  versioning_configuration { status = "Enabled" }
}
resource "aws_s3_bucket_lifecycle_configuration" "scratch" {
  bucket     = aws_s3_bucket.lake.id
  depends_on = [aws_s3_bucket_versioning.lake]
  dynamic "rule" {
    for_each = toset(["athena-results", "staging"])
    content {
      id     = rule.value
      status = "Enabled"
      filter { prefix = "${rule.value}/" }
      expiration { days = 7 }
      noncurrent_version_expiration { noncurrent_days = 7 }
    }
  }
  rule {
    id     = "bronze-transition"
    status = "Enabled"
    filter { prefix = "bronze/" }
    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }
  }
}
resource "aws_s3_bucket_policy" "lake" {
  bucket     = aws_s3_bucket.lake.id
  depends_on = [aws_s3_bucket_public_access_block.lake]
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Sid = "TLS", Effect = "Deny", Principal = "*", Action = "s3:*", Resource = [local.arn, "${local.arn}/*"], Condition = { Bool = { "aws:SecureTransport" = "false" } } },
    { Sid = "WriteOnce", Effect = "Deny", Principal = "*", Action = "s3:PutObject", Resource = ["${local.arn}/bronze/*", "${local.arn}/manifests/*"], Condition = { Null = { "s3:if-none-match" = "true" } } }
  ] })
}
resource "aws_s3_object" "scripts" {
  for_each    = local.artifacts
  bucket      = aws_s3_bucket.lake.id
  key         = "scripts/${each.key}"
  source      = each.value
  source_hash = filesha256(each.value)
  depends_on  = [aws_s3_bucket_versioning.lake]
}
