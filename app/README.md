# app/ – Streamlit demo app (Ozan)

The app shows IAM decisions live: sign in as a demo user, assume a role with STS, then try S3 operations or trigger the Lambda, and see which calls are allowed or denied and why.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit UI: sign-in sidebar, Lambda tab, S3 tab, activity log |
| `iam_demo.py` | AWS logic: STS AssumeRole, S3 calls, Lambda invoke, deny type, matching policy statements |
| `requirements.txt` | Python dependencies |

## How it works

0. **Without a role:** "Continue without a role" uses only the user's own keys. The demo users have no S3 permissions of their own, so every S3 call is denied: permissions come from roles.
1. **Sign in:** pick a demo user (`ayse`, `mehmet`, `admin-user`). Each is a local AWS CLI profile with long-term keys, used **only** to call `sts:AssumeRole`.
2. **Assume role:** STS returns temporary credentials valid for 1 hour. For the admin role an MFA code field appears; with a code the session carries `aws:MultiFactorAuthPresent = true`.
3. **Act:** every S3 or Lambda call uses only the temporary credentials. The app has no permission checks of its own: AWS decides.
4. **Explain:** the result shows the AWS error code, the deny type (*implicit*: no policy allows it; *explicit*: a policy denies it) and the statements of `policies/<role>.json` that cover the call.

## Run

From the repository root:

```bash
python -m venv .venv
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -r app/requirements.txt
streamlit run app/app.py
```

Needed first:
- `config.yaml` in the repository root (Emir generates it from `terraform output`; format in `config.example.yaml`)
- AWS CLI profiles `ayse`, `mehmet`, `admin-user`: `aws configure --profile ayse` etc.

## Contract with the infrastructure (Emir)

- `policies/developer.json`, `analyst.json`, `admin.json`: the roles' permission policies as plain IAM JSON. Bucket ARNs may use wildcards (e.g. `arn:aws:s3:::iamdemo-*-dev/*`) so the files contain no account data; the app matches them like IAM does.
- The Developer role may invoke the Lambda (`lambda:InvokeFunction`).
- Role max session duration is at least 1 hour (the default).

## Demo script

| # | Sidebar | Where | Action | Expected |
| --- | --- | --- | --- | --- |
| 0a | ayse, **Continue without a role** | S3 tab | List dev | ❌ implicit (the user has no S3 permissions) |
| 0b | ayse → developer | S3 tab | List dev | ✅ (the permission comes from the role) |
| 1 | ayse → developer | Lambda tab | Write to reports | ✅ |
| 2 | ayse → developer | Lambda tab | Write to dev | ❌ implicit |
| 3 | mehmet → analyst | S3 tab | Read the Lambda's report in reports (List first to see its key) | ✅ |
| 4 | mehmet → analyst | S3 tab | Upload to reports | ❌ implicit |
| 5 | ayse → developer | S3 tab | Upload to dev | ✅ |
| 6 | ayse → developer | S3 tab | Read from reports | ❌ implicit |
| 7 | mehmet → admin | Sidebar | Assume role | ❌ implicit (STS) |
| 8a | admin-user → admin, no MFA code | S3 tab | Delete a file | ❌ explicit |
| 8b | admin-user → admin, with MFA code | S3 tab | Delete the same file | ✅ |
| 9 | – | AWS console | CloudTrail → Event history, filter by AssumeRole | Denied call from 7 |
