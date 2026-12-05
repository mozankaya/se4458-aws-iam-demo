# CLAUDE.md – Project context

This repository is an AWS IAM demo project for a university course (SE 4458). The presentation is on December 10, 2026. Team: Emir (infrastructure, policies) and Ozan (application). We write the code with Claude, but we will explain every line in the presentation: keep code short and readable, and explain important decisions.

Everything in this repository (code, comments, docs, commit messages, PR descriptions) is written in English.

## Goal

Demonstrate the core concepts of AWS IAM live: users, roles, identity-based and trust policies, least privilege, temporary credentials with STS, implicit vs. explicit deny, MFA conditions, service roles (Lambda), and auditing with CloudTrail. The app itself stays simple; the focus is the IAM setup.

## Scenario

- One region: `eu-north-1` (Stockholm). The AWS account is an AWS free plan project; its AWS-managed service control policies (SCPs) block creating S3 buckets and Lambda functions in other regions, and deny `iam:CreateGroup`.
- S3 buckets: `iamdemo-<suffix>-dev` (developer files) and `iamdemo-<suffix>-reports` (company reports). Called "dev" and "reports" in docs. Real names live in `config.yaml`.
- The bucket suffix is **exactly 4 characters** (Terraform: `random_id` with `byte_length = 2`). The policies match the buckets as `iamdemo-????-dev` / `iamdemo-????-reports` (`?` = one character), because IAM's `*` also matches `/` and `iamdemo-*-dev/*` would reach objects in the reports bucket. Any other suffix length makes every role match no bucket.
- Users: `ayse` (developer), `mehmet` (analyst), `admin-user` (admin and admin-mfa; virtual MFA device, created manually with the device name `admin-user`). No IAM groups: the free plan SCP denies them, because AWS wants people to sign in through IAM Identity Center. The users have no S3 permissions of their own; all S3 access comes from a role.
- Flow: user (own AWS CLI profile) → `sts:AssumeRole`, allowed by the user's own policy → temporary credentials → S3. Lambda: Lambda → service role → S3.

## IAM setup

- **Role trust policies** trust the account (`arn:aws:iam::<ACCOUNT_ID>:root`), so **who may assume which role is decided by each user's policy**, which allows `sts:AssumeRole` only on that user's own role(s). The admin-mfa trust policy also requires `aws:MultiFactorAuthPresent = true`, so it can only be assumed with an MFA code.
- **Roles:** `iamdemo-developer`, `iamdemo-analyst`, `iamdemo-admin`, `iamdemo-admin-mfa` (admin-user may assume both admin roles).

| Role | dev | reports | Note |
| --- | --- | --- | --- |
| Developer | List, read, write | No access | No delete; may invoke the Lambda |
| Analyst | No access | List, read | No write |
| Admin | `s3:*` | `s3:*` | Unconditional explicit deny on `s3:DeleteObject`; assumed without MFA |
| Admin-MFA | `s3:*` | `s3:*` | May delete; trust policy requires MFA when the role is assumed |
| Lambda role | No access | `s3:PutObject` only | Plus `AWSLambdaBasicExecutionRole`; no keys in code |

- `s3:ListBucket` goes on the bucket ARN; `s3:GetObject` / `s3:PutObject` go on `bucket/*`.
- **Why two admin roles:** MFA is checked only when a role is assumed. AWS docs: "The temporary credentials returned by `AssumeRole` do not include MFA information in the context, so you cannot check individual API operations for MFA." A permission-policy condition on `aws:MultiFactorAuthPresent` in a role therefore never sees MFA (our first design, a delete deny with `BoolIfExists ... = false`, denied every delete). The MFA check lives in the admin-mfa trust policy instead.
- Access keys: each demo user gets **two** access keys (the IAM maximum), one for Emir and one for Ozan, so both can run the demo from their own machine and each key can be deleted on its own.
- CloudTrail: no setup. Event history keeps management events for 90 days; the denied `AssumeRole` shows there with `errorCode: AccessDenied`. S3 object operations are data events and do **not** appear in Event history.

## Demo scenarios (in this order)

| # | Who | Action | Result | Deny type |
| --- | --- | --- | --- | --- |
| 0a | ayse, without a role | Lists dev | AccessDenied | Implicit (the user has no S3 permissions) |
| 0b | ayse → Developer | Lists dev | Success (the permission comes from the role) | – |
| 1 | Lambda (triggered as Developer) | Writes a report to reports | Success | – |
| 2 | Lambda | Tries to write to dev | AccessDenied | Implicit |
| 3 | Analyst | Reads the report from 1 | Success | – |
| 4 | Analyst | Uploads to reports | AccessDenied | Implicit |
| 5 | Developer | Uploads to dev | Success | – |
| 6 | Developer | Reads reports | AccessDenied | Implicit |
| 7 | mehmet | Assumes the Admin role | AccessDenied (STS) | Implicit |
| 8a | admin-user → Admin (no MFA) | Deletes a file | AccessDenied | Explicit |
| 8b | admin-user → Admin-MFA (with MFA code) | Deletes the same file | Success | – |
| 9 | – | CloudTrail Event history: the denied AssumeRole from 7 | – | – |

## Folders and owners

- `infra/` (Terraform), `policies/` (JSON policies) → Emir.
- `app/` (Streamlit), `lambda/` (code) → Ozan. Lambda role and deployment → Emir (Terraform zips `lambda/`).
- `docs/` → diagrams and slides.
- Contracts between the two sides, fixed together:
  1. `config.example.yaml`: names and format. Emir generates the real `config.yaml` from `terraform output`.
  2. `policies/<role>.json` (`developer.json`, `analyst.json`, `admin.json`, `admin-mfa.json`): permission policies. The app reads them to show the matching statement next to each result.

## Presentation

- Part 1 (topic, slides): Emir presents.
- Part 2 (demo): Ozan presents; Emir explains the policies.

## Rules

- The repo is public: never commit AWS keys, `.env`, `config.yaml`, `*.tfstate*` or `.terraform/`.
- Access keys of the demo users are created manually with the AWS CLI, **not** with Terraform (state would store the secret in plain text).
- Claude Code writes code; `terraform plan`, `terraform apply`, `terraform destroy` and all `aws` commands are always run by a human. `.claude/settings.json` blocks them for Claude Code's Bash tool and blocks reading `.env`, `config.yaml` and `~/.aws/`. On Windows with Git Bash, these Bash deny rules also turn Claude Code's PowerShell tool off, so it cannot be used to get around them.
- Follow least privilege in policies; do not use `*` for resources or actions unless there is a stated reason.
- Role sessions last 1 hour (the default maximum), so credentials do not expire during the demo and the MFA code for admin-mfa is entered only once.
- Workflow: `infra` and `app` branches, merged into `main` through Pull Requests.
- After the demo: delete the manually created access keys and the MFA device, then `terraform destroy` (steps in `infra/README.md`).
- `.terraform.lock.hcl` is committed (it pins the provider versions); `*.tfplan` and `*_accessKeys.csv` are ignored.
