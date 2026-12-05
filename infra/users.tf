# Demo users. They get NO S3 permissions of their own: everything they can do
# on S3 comes from a role. Access keys and the admin MFA device are created by
# hand (see README.md), never here: Terraform state would hold the secret.
resource "aws_iam_user" "demo" {
  for_each      = local.roles
  name          = each.value
  force_destroy = true # destroy also removes the hand-made access keys and MFA
}

# The only permission of each user: assume its own role, and no other role.
# This, not the trust policy, decides who may use which role.
# admin-user may also assume iamdemo-admin-mfa (with an MFA code, roles.tf).
# (No IAM groups: the AWS free plan's SCPs deny iam:CreateGroup; AWS wants
# people to sign in through IAM Identity Center instead.)
resource "aws_iam_user_policy" "assume_own_role" {
  for_each = local.roles
  name     = "assume-iamdemo-${each.key}"
  user     = aws_iam_user.demo[each.key].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Resource = concat(
        [aws_iam_role.demo[each.key].arn],
        each.key == "admin" ? [aws_iam_role.admin_mfa.arn] : []
      )
    }]
  })
}
