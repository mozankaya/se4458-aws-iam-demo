# CLAUDE.md – Project context

This repository is an AWS IAM demo project for a university course (SE 4458). The presentation is on December 10, 2026. Team: Emir (infrastructure, policies) and Ozan (application). We write the code with Claude, but we will explain every line in the presentation: keep code short and readable, and explain important decisions.

Everything in this repository (code, comments, docs, commit messages, PR descriptions) is written in English.

## Goal

Demonstrate the core concepts of AWS IAM live: users, groups, roles, identity-based and trust policies, least privilege, temporary credentials with STS, implicit vs. explicit deny, MFA conditions, service roles (Lambda), and auditing with CloudTrail. The app itself stays simple; the focus is the IAM setup.

## Scenario

- One region: `eu-central-1`.
- S3 buckets: `iamdemo-<suffix>-dev` (developer files) and `iamdemo-<suffix>-reports` (company reports). Called "dev" and "reports" in docs. Real names live in `config.yaml`.
- Users and groups: `ayse` → Developers, `mehmet` → Analysts, `admin-user` → Admins (virtual MFA device).
- Flow: user (own AWS CLI profile) → `sts:AssumeRole`, allowed by the group's policy → temporary credentials → S3. Lambda: Lambda → service role → S3.

## IAM setup

- **Role trust policies** (developer, analyst, admin) trust the account (`arn:aws:iam::<ACCOUNT_ID>:root`). A group cannot be a trust policy principal, so **who may assume which role is decided by each group's policy**, which allows `sts:AssumeRole` only on its own role.
- **Roles:** `iamdemo-developer`, `iamdemo-analyst`, `iamdemo-admin`.

| Role | dev | reports | Note |
| --- | --- | --- | --- |
| Developer | List, read, write | No access | No delete; may invoke the Lambda |
| Analyst | No access | List, read | No write |
| Admin | `s3:*` | `s3:*` | Explicit deny on `s3:DeleteObject` with `BoolIfExists aws:MultiFactorAuthPresent = false` |
| Lambda role | No access | `s3:PutObject` only | Plus `AWSLambdaBasicExecutionRole`; no keys in code |

- `s3:ListBucket` goes on the bucket ARN; `s3:GetObject` / `s3:PutObject` go on `bucket/*`.
- Fallback if the MFA condition fails: unconditional explicit deny on delete for Admin.
- CloudTrail: no setup. Event history keeps management events for 90 days; the denied `AssumeRole` shows there with `errorCode: AccessDenied`. S3 object operations are data events and do **not** appear in Event history.
- Ozan's own IAM user `ozan-dev`: may assume the three demo roles, `lambda:InvokeFunction`, `cloudtrail:LookupEvents`.

## Demo scenarios (in this order)

| # | Who | Action | Result | Deny type |
| --- | --- | --- | --- | --- |
| 1 | Lambda (triggered as Developer) | Writes a report to reports | Success | – |
| 2 | Lambda | Tries to write to dev | AccessDenied | Implicit |
| 3 | Analyst | Reads the report from 1 | Success | – |
| 4 | Analyst | Uploads to reports | AccessDenied | Implicit |
| 5 | Developer | Uploads to dev | Success | – |
| 6 | Developer | Reads reports | AccessDenied | Implicit |
| 7 | mehmet | Assumes the Admin role | AccessDenied (STS) | Implicit |
| 8a | Admin, no MFA | Deletes a file | AccessDenied | Explicit |
| 8b | Admin, with MFA | Deletes the same file | Success | – |
| 9 | – | CloudTrail Event history: the denied AssumeRole from 7 | – | – |

## Folders and owners

- `infra/` (Terraform), `policies/` (JSON policies) → Emir.
- `app/` (Streamlit), `lambda/` (code) → Ozan. Lambda role and deployment → Emir (Terraform zips `lambda/`).
- `docs/` → diagrams and slides.
- Contracts between the two sides, fixed together:
  1. `config.example.yaml`: names and format. Emir generates the real `config.yaml` from `terraform output`.
  2. `policies/<role>.json` (`developer.json`, `analyst.json`, `admin.json`): permission policies. The app reads them to show the matching statement next to each result.

## Presentation

- Part 1 (topic, slides): Emir presents.
- Part 2 (demo): Ozan presents; Emir explains the policies.

## Rules

- The repo is public: never commit AWS keys, `.env`, `config.yaml`, `*.tfstate*` or `.terraform/`.
- Access keys of the demo users are created manually with the AWS CLI, **not** with Terraform (state would store the secret in plain text).
- Claude Code writes code; `terraform apply` and `terraform destroy` are always run by a human. `.claude/settings.json` blocks them and blocks reading `.env`, `config.yaml` and `~/.aws/`.
- Follow least privilege in policies; do not use `*` for resources or actions unless there is a stated reason.
- Role sessions last 1 hour (the default maximum), so credentials do not expire during the demo and the Admin MFA code is entered only once.
- Workflow: `infra` and `app` branches, merged into `main` through Pull Requests.
- After the demo: `terraform destroy`, delete the manually created access keys, disable `ozan-dev`.
