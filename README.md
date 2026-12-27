# AWS IAM Demo – Secure Company File Store

SE 4458 Software Architecture & Design of Modern Large Scale Systems, Assignment 1.

**Team:** Emir Ertunç, Mehmet Ozan Kaya

## Project

A small company keeps its files in two AWS S3 buckets. Thanks to AWS IAM, each employee can access only the files they need for their job. The demo app signs in as a demo user, assumes a role temporarily through STS, and tries an operation on S3. The result is shown on screen as success or `AccessDenied`, together with the deny type (implicit or explicit) and the matching policy statement.

| Role | dev | reports |
| --- | --- | --- |
| Developer | List, read, write | No access |
| Analyst | No access | List, read |
| Admin | Full access except delete (explicit deny) | Full access except delete (explicit deny) |
| Admin-MFA | Full access, including delete | Full access, including delete |

The Admin-MFA role can only be assumed with an MFA code. The users have no S3 permissions of their own.

A Lambda function writes reports to the reports bucket only, with no keys in its code, using nothing but the permissions of its own role. A denied role assumption is then shown in CloudTrail Event history.

## Repository layout

```
infra/      AWS infrastructure (Terraform)              – Emir
policies/   IAM policy JSON files                        – Emir
app/        Streamlit demo app (Python + boto3)          – Ozan
lambda/     Report generator Lambda code                 – Ozan
tests/      Unit tests for the app (no AWS access)       – Ozan
```

## Tech stack

Python, boto3, Streamlit, Terraform, AWS IAM, STS, S3, Lambda, CloudTrail

## Setup

Requirements: Python 3, Terraform 1.6 or newer, AWS CLI v2 and an AWS CLI profile with admin rights. Everything runs in `eu-north-1`.

1. **Infrastructure:** create the AWS resources with Terraform. This also writes the real `config.yaml` (format: `config.example.yaml`). Steps: [infra/README.md](infra/README.md).
2. **MFA and access keys:** create the virtual MFA device of `admin-user` and the demo users' access keys by hand (same file).
3. **Profiles:** add a local AWS CLI profile for each demo user: `aws configure --profile ayse` (also `mehmet`, `admin-user`).
4. **App:** from the repository root:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
   pip install -r app/requirements.txt
   streamlit run app/app.py
   ```

The demo scenarios and their expected results are in [app/README.md](app/README.md). The unit tests need no AWS access: `python -m unittest discover tests`.

## Security

- The repo is public: AWS access keys, `.env`, `config.yaml` and Terraform state are **never** committed (they are in `.gitignore`).
- Demo users' access keys are created manually, not with Terraform.
- All AWS resources and keys are deleted after the demo.
