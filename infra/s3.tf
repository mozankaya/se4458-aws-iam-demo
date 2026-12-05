# 2 random bytes = exactly 4 hex characters. The policies in ../policies match
# the buckets as iamdemo-????-dev / iamdemo-????-reports, so the length matters.
resource "random_id" "suffix" {
  byte_length = 2
}

# Two buckets: aws_s3_bucket.demo["dev"] and aws_s3_bucket.demo["reports"].
resource "aws_s3_bucket" "demo" {
  for_each      = toset(["dev", "reports"])
  bucket        = "iamdemo-${random_id.suffix.hex}-${each.key}"
  force_destroy = true # terraform destroy also deletes the objects inside
}

# Nothing in these buckets may ever become public.
resource "aws_s3_bucket_public_access_block" "demo" {
  for_each                = aws_s3_bucket.demo
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
