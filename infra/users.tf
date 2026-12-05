# Demo users. They get NO S3 permissions of their own: everything they can do
# on S3 comes from a role. Access keys and the admin MFA device are created by
# hand (see README.md), never here: Terraform state would hold the secret.
resource "aws_iam_user" "demo" {
  for_each      = local.roles
  name          = each.value.user
  force_destroy = true # destroy also removes the hand-made access keys and MFA
}

resource "aws_iam_group" "demo" {
  for_each = local.roles
  name     = each.value.group
}

resource "aws_iam_user_group_membership" "demo" {
  for_each = local.roles
  user     = aws_iam_user.demo[each.key].name
  groups   = [aws_iam_group.demo[each.key].name]
}

# The only permission of each group: assume its own role, and no other role.
# This, not the trust policy, decides who may use which role.
resource "aws_iam_group_policy" "assume_own_role" {
  for_each = local.roles
  name     = "assume-iamdemo-${each.key}"
  group    = aws_iam_group.demo[each.key].name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "sts:AssumeRole"
      Resource = aws_iam_role.demo[each.key].arn
    }]
  })
}
