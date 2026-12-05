# app/ – Streamlit demo app (Ozan)

The app shows IAM decisions live: sign in as a demo user, assume a role with STS, then try S3 operations or trigger the Lambda, and see which calls are allowed or denied and why.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit UI: sign-in sidebar, Lambda tab, S3 tab, activity log |
| `iam_demo.py` | AWS logic: STS AssumeRole, S3 calls, Lambda invoke, deny type, matching policy statements |
| `requirements.txt` | Python dependencies (pinned) |
| `../tests/test_iam_demo.py` | Unit tests, no AWS access needed |

## How it works

0. **Without a role:** "Continue without a role" uses only the user's own keys. The demo users have no S3 permissions of their own, so every S3 call is denied: permissions come from roles.
1. **Sign in:** pick a demo user (`ayse`, `mehmet`, `admin-user`). Each is a local AWS CLI profile with long-term keys, used **only** to call `sts:AssumeRole`.
2. **Assume role:** STS returns temporary credentials valid for 1 hour. The role is assumed once; the app never re-assumes it on its own. If the session expires, the app says so and you press "Assume role" again. For roles whose name ends in `-mfa` (the `admin-mfa` role) an MFA code field appears (6 digits, checked before calling STS). AWS checks MFA **only when the role is assumed**: the role's trust policy refuses the call without a valid code. The temporary credentials themselves carry no MFA information, so an MFA condition in a role's permission policy could never be met; that is why MFA protection is a separate role.
3. **Act:** every S3 or Lambda call uses only the temporary credentials. The app has no permission checks of its own: AWS decides.
4. **Explain:** the result shows the AWS error code, the deny type and the statements of `policies/<role>.json` that cover the call.
    - *Implicit deny:* no policy allows the call.
    - *Explicit deny:* a policy denies it. Detected from the AWS message or, if S3 only says "Access Denied", from a matching `Deny` statement in the role's policy file.
    - Statements with a `Condition` get a note: they apply only if the condition is met.
5. **Errors never crash the app:** AWS errors and local ones (unknown profile, missing credentials, no network) are shown as results. Without `config.yaml` the app shows where to get it and stops.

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

Tests (no AWS access, no extra packages):

```bash
python -m unittest discover tests
```

## Contract with the infrastructure (Emir)

- `policies/developer.json`, `analyst.json`, `admin.json`: the roles' permission policies as plain IAM JSON. Bucket ARNs use a 4-character wildcard (`arn:aws:s3:::iamdemo-????-dev/*`) so the files contain no account data. `?` matches exactly one character; `*` would also match `/` and reach the other bucket. The app matches them like IAM does.
- The Developer role may invoke the Lambda (`lambda:InvokeFunction`).
- Role max session duration is at least 1 hour (the default).

## Demo script

| # | Sidebar | Where | Action | Expected |
| --- | --- | --- | --- | --- |
| 0a | ayse, **Continue without a role** | S3 tab | List dev | ❌ implicit (the user has no S3 permissions) |
| 0b | ayse → developer | S3 tab | List dev | ✅ (the permission comes from the role) |
| 1 | ayse → developer | Lambda tab | Write to reports | ✅ |
| 2 | ayse → developer | Lambda tab | Write to dev | ❌ implicit |
| 3 | mehmet → analyst | S3 tab | Read in reports (the key field already shows the Lambda's report) | ✅ |
| 4 | mehmet → analyst | S3 tab | Upload to reports | ❌ implicit |
| 5 | ayse → developer | S3 tab | Upload `report.txt` to dev | ✅ |
| 6 | ayse → developer | S3 tab | Read from reports | ❌ implicit |
| 7 | mehmet → admin | Sidebar | Assume role | ❌ implicit (STS) |
| 8a | admin-user → admin | S3 tab | Delete `report.txt` in dev | ❌ explicit (`s3:*` is allowed, but the Deny on delete wins) |
| 8b | admin-user → admin-mfa, with MFA code | S3 tab | Delete the same file | ✅ |
| 8c | admin-user → admin-mfa, no MFA code | Sidebar | Assume role | ❌ implicit (the trust policy requires MFA) |
| 9 | – | AWS console | CloudTrail → Event history, Event name = AssumeRole | Denied call from 7 |

Scenario 9: the event can take a few minutes to appear. If it is not in `eu-north-1`, check `us-east-1` too (calls to the global STS endpoint are logged there).
