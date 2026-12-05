"""AWS logic of the demo, kept separate from the UI.

Flow: IAM user (local AWS CLI profile) -> STS AssumeRole -> temporary
credentials -> S3 or Lambda. Every call returns a Result instead of raising,
so the UI can show "success" or "AccessDenied" side by side.
"""

import json
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import boto3
import yaml
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"
POLICIES_DIR = ROOT / "policies"

SESSION_SECONDS = 3600  # 1 hour: no expiry during the demo, MFA code entered once

# UI operation -> IAM action it needs
S3_ACTIONS = {
    "List": "s3:ListBucket",
    "Read": "s3:GetObject",
    "Upload": "s3:PutObject",
    "Delete": "s3:DeleteObject",
}


@dataclass
class Result:
    ok: bool
    message: str
    error_code: str = ""
    deny_type: str = ""  # "Implicit" or "Explicit" when access was denied


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _failure(code: str, message: str) -> Result:
    """Turn an AWS error into a Result and classify the deny.

    Explicit deny: a policy says "Deny" (AWS mentions "explicit deny").
    Implicit deny: no policy says "Allow", so the default deny applies.
    """
    deny_type = ""
    if "AccessDenied" in code:
        deny_type = "Explicit" if "explicit deny" in message.lower() else "Implicit"
    return Result(False, message, code, deny_type)


def _from_client_error(error: ClientError) -> Result:
    err = error.response["Error"]
    return _failure(err.get("Code", "Error"), err.get("Message", ""))


# --- Step 1: sign in as a user and assume a role ------------------------------------

def user_session(config: dict, profile: str) -> boto3.Session:
    """Session with the user's own long-term keys, WITHOUT a role.

    The demo users have no S3 permissions of their own, so every S3 call
    from this session is denied. This shows that permissions come from the
    role, not from the user (scenario 0a).
    """
    return boto3.Session(profile_name=profile, region_name=config["region"])


def assume_role(config: dict, profile: str, role: str, mfa_code: str = ""):
    """Ask STS for temporary credentials of `role`, signed in as `profile`.

    The user's long-term keys are used only for this call. If an MFA code is
    given, the role session carries aws:MultiFactorAuthPresent = true, which
    the Admin delete permission requires.

    Returns (Result, session). The session is None when STS refuses.
    """
    sts = user_session(config, profile).client("sts")
    params = {
        "RoleArn": config["roles"][role],
        "RoleSessionName": f"{profile}-demo",  # shows up in CloudTrail
        "DurationSeconds": SESSION_SECONDS,
    }
    if mfa_code:
        params["SerialNumber"] = config["admin_mfa_serial"]
        params["TokenCode"] = mfa_code

    try:
        creds = sts.assume_role(**params)["Credentials"]
    except ClientError as e:
        return _from_client_error(e), None

    session = boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=config["region"],
    )
    expires = creds["Expiration"].strftime("%H:%M UTC")
    return Result(True, f"Temporary credentials valid until {expires}"), session


def whoami(session: boto3.Session) -> str:
    """ARN of the identity behind a session, e.g. assumed-role/iamdemo-analyst/mehmet-demo."""
    return session.client("sts").get_caller_identity()["Arn"]


# --- Step 2: S3 operations with the temporary credentials -------------------------

def run_s3(session, operation: str, bucket: str, key: str = "", text: str = "") -> Result:
    """Run one S3 operation. There is no permission check here: AWS decides."""
    s3 = session.client("s3")
    try:
        if operation == "List":
            resp = s3.list_objects_v2(Bucket=bucket)
            keys = [obj["Key"] for obj in resp.get("Contents", [])]
            return Result(True, "\n".join(keys) or "(bucket is empty)")
        if operation == "Read":
            body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
            return Result(True, body.decode("utf-8", errors="replace"))
        if operation == "Upload":
            s3.put_object(Bucket=bucket, Key=key, Body=text.encode())
            return Result(True, f"Uploaded {key}")
        if operation == "Delete":
            s3.delete_object(Bucket=bucket, Key=key)
            return Result(True, f"Deleted {key}")
    except ClientError as e:
        return _from_client_error(e)
    raise ValueError(f"Unknown operation: {operation}")


# --- Service role: the Lambda --------------------------------------------------

def invoke_report_lambda(session, config: dict, bucket: str) -> Result:
    """Trigger the report generator Lambda with the assumed role (Developer).

    The Lambda has no keys in its code; whether its write succeeds depends
    only on the Lambda's own role, not on the role that triggered it.
    """
    try:
        resp = session.client("lambda").invoke(
            FunctionName=config["lambda_name"],
            Payload=json.dumps({"bucket": bucket}).encode(),
        )
    except ClientError as e:
        return _from_client_error(e)
    payload = json.loads(resp["Payload"].read())
    if payload.get("ok"):
        return Result(True, payload["message"])
    return _failure(payload.get("error_code", "Error"), payload.get("message", str(payload)))


# --- Explain the result with the policy -------------------------------------------

def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def matching_statements(role: str, action: str, resource_arn: str) -> list:
    """Statements of policies/<role>.json that cover this action on this resource.

    Used to show *why* AWS allowed or denied a call. Wildcards such as
    "s3:*" or "arn:aws:s3:::iamdemo-*-dev/*" are matched like IAM does.
    Returns [] if the file is missing or no statement matches (implicit deny).
    """
    path = POLICIES_DIR / f"{role}.json"
    if not path.exists():
        return []
    policy = json.loads(path.read_text(encoding="utf-8"))
    matches = []
    for stmt in _as_list(policy.get("Statement", [])):
        actions = [a.lower() for a in _as_list(stmt.get("Action", []))]
        resources = _as_list(stmt.get("Resource", []))
        if any(fnmatchcase(action.lower(), a) for a in actions) and \
           any(fnmatchcase(resource_arn, r) for r in resources):
            matches.append(stmt)
    return matches


def resource_arn(operation: str, bucket: str, key: str) -> str:
    """ListBucket applies to the bucket ARN, object actions to bucket/key."""
    if operation == "List":
        return f"arn:aws:s3:::{bucket}"
    return f"arn:aws:s3:::{bucket}/{key}"


def has_policy_file(role: str) -> bool:
    return (POLICIES_DIR / f"{role}.json").exists()
