# AWS IAM Demo – Secure Company File Store

SE 4458 Software Architecture & Design of Modern Large Scale Systems, Assignment 1.

**Team:** Emir Ertunç, Mehmet Ozan Kaya

## Project

A small company keeps its files in two AWS S3 buckets. Thanks to AWS IAM, each employee can access only the files they need for their job. The demo app signs in as a demo user, assumes a role temporarily through STS, and tries an operation on S3. The result is shown on screen as success or `AccessDenied`, together with the deny type (implicit or explicit) and the matching policy statement.

| Role | dev | reports |
| --- | --- | --- |
| Developer | List, read, write | No access |
| Analyst | No access | List, read |
| Admin | Full access | Full access; delete is explicitly denied without MFA |

A Lambda function writes reports to the reports bucket only, with no keys in its code, using nothing but the permissions of its own role. A denied role assumption is then shown in CloudTrail Event history.

## Repository layout

```
infra/      AWS infrastructure (Terraform)              – Emir
policies/   IAM policy JSON files                        – Emir
app/        Streamlit demo app (Python + boto3)          – Ozan
lambda/     Report generator Lambda code                 – Ozan
docs/       Diagrams and presentation
```

## Tech stack

Python, boto3, Streamlit, Terraform, AWS IAM, STS, S3, Lambda, CloudTrail

## Setup

> This section will be completed as the infrastructure and the app are built.

1. Infrastructure: see `infra/README.md`. Its output is the real `config.yaml` (format: `config.example.yaml`).
2. Configure a local AWS CLI profile for each demo user: `aws configure --profile ayse` (also `mehmet`, `admin-user`).
3. App: see `app/README.md`.

## Security

- The repo is public: AWS access keys, `.env`, `config.yaml` and Terraform state are **never** committed (they are in `.gitignore`).
- Demo users' access keys are created manually, not with Terraform.
- All AWS resources and keys are deleted after the demo.
