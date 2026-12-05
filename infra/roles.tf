# Roles iamdemo-developer, iamdemo-analyst, iamdemo-admin.
# Trust policy: the role trusts this account. The user policies in users.tf
# decide which user may assume which role.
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

# iamdemo-admin-mfa: the only role that may delete objects. MFA is checked
# HERE, in the trust policy, when the role is assumed: the credentials that
# AssumeRole returns carry no MFA information, so a permission policy cannot
# check MFA on later calls (see CLAUDE.md).
resource "aws_iam_role" "admin_mfa" {
  name                 = "iamdemo-admin-mfa"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = "arn:aws:iam::${data.aws_caller_identity.current.account_id}:root" }
      Action    = "sts:AssumeRole"
      Condition = { Bool = { "aws:MultiFactorAuthPresent" = "true" } }
    }]
  })
}

resource "aws_iam_role_policy" "admin_mfa" {
  name   = "iamdemo-admin-mfa"
  role   = aws_iam_role.admin_mfa.id
  policy = file("${path.module}/../policies/admin-mfa.json")
}
