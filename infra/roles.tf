# Roles iamdemo-developer, iamdemo-analyst, iamdemo-admin.
# Trust policy: the role trusts this account. A group cannot be a principal,
# so the group policies in users.tf decide which user may assume which role.
resource "aws_iam_role" "demo" {
  for_each             = local.roles
  name                 = "iamdemo-${each.key}"
  max_session_duration = 3600 # 1 hour: credentials last the whole demo

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# Permission policies come unchanged from ../policies/<role>.json, the same
# files the app shows next to each result.
resource "aws_iam_role_policy" "demo" {
  for_each = local.roles
  name     = "iamdemo-${each.key}"
  role     = aws_iam_role.demo[each.key].id
  policy   = file("${path.module}/../policies/${each.key}.json")
}
