# Service role: only the Lambda service may assume it. The function code has
# no keys; it gets temporary credentials of this role automatically.
resource "aws_iam_role" "lambda" {
  name = "iamdemo-lambda-report"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# AWS managed policy: write logs to CloudWatch Logs, nothing else.
resource "aws_iam_role_policy_attachment" "lambda_logs" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# The only S3 permission: put objects into the reports bucket (no read, no list).
resource "aws_iam_role_policy" "lambda_put_reports" {
  name = "put-reports"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "s3:PutObject"
      Resource = "${aws_s3_bucket.demo["reports"].arn}/*"
    }]
  })
}

# Zip ../lambda (Ozan's code) without its README.
data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda"
  excludes    = ["README.md"]
  output_path = "${path.module}/build/lambda.zip"
}

resource "aws_lambda_function" "report" {
  function_name    = "iamdemo-report-generator"
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  timeout          = 10 # seconds; the default 3 s is tight on a cold start
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
}
