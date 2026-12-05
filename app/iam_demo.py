"""AWS logic of the demo, kept separate from the UI.

Flow: IAM user (local AWS CLI profile) -> STS AssumeRole -> temporary
credentials -> S3 or Lambda. Every call returns a Result instead of raising,
so the UI can show "success" or "AccessDenied" side by side and never crashes.
"""

import json
import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import boto3
import yaml
from botocore.exceptions import BotoCoreError, ClientError

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.yaml"
POLICIES_DIR = ROOT / "policies"

# 1 hour. The role is assumed once and the MFA code is entered once;
# the app never re-assumes a role on its own.
SESSION_SECONDS = 3600


def needs_mfa(role: str) -> bool:
    """Roles whose trust policy requires MFA end in "-mfa" (e.g. admin-mfa).

    AWS checks MFA only when a role is assumed: the temporary credentials
    from AssumeRole do not carry MFA information, so an MFA condition in a
    role's permission policy can never be met. That is why MFA lives in the
    trust policy of a separate role.
    """
    return role.endswith("-mfa")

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
    key: str = ""        # object key written by the Lambda (used in scenario 3)


def load_config():
    """The settings from config.yaml, or None if the file does not exist yet."""
    if not CONFIG_PATH.exists():
        return None
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


# --- Errors --------------------------------------------------------------------

def _failure(code: str, message: str) -> Result:
    """Turn an AWS error into a Result and classify the deny.

    Explicit deny: a policy says "Deny" (AWS often says "explicit deny").
    Implicit deny: no policy says "Allow", so the default deny applies.
    run_s3 double-checks explicit denies against the policy files.
    """
    deny_type = ""
    if "AccessDenied" in code:
        deny_type = "Explicit" if "explicit deny" in message.lower() else "Implicit"
    if code in ("ExpiredToken", "ExpiredTokenException"):
        message = "The role session has expired: assume the role again. " + message
    return Result(False, message, code, deny_type)


def _from_error(error: Exception) -> Result:
    """ClientError: AWS answered with an error (e.g. AccessDenied).
    BotoCoreError: no answer at all (unknown profile, no credentials, no network)."""
    if isinstance(error, ClientError):
        err = error.response["Error"]
        return _failure(err.get("Code", "Error"), err.get("Message", ""))
    return Result(False, str(error), type(error).__name__)


AWS_ERRORS = (ClientError, BotoCoreError)


# --- Step 1: sign in as a user, with or without a role -----------------------------

def _user_session(config: dict, profile: str) -> boto3.Session:
    """Session with the user's own long-term keys (local AWS CLI profile)."""
    return boto3.Session(profile_name=profile, region_name=config["region"])


def sign_in_without_role(config: dict, profile: str):
    """Use only the user's own keys, WITHOUT a role (scenario 0a).

    The demo users have no S3 permissions of their own, so every S3 call
    from this session is denied: permissions come from roles.
    Returns (Result, session). The session is None if the sign-in fails.
    """
    try:
        session = _user_session(config, profile)
        session.client("sts").get_caller_identity()  # checks that the keys work
    except AWS_ERRORS as e:
        return _from_error(e), None
    return Result(True, f"Signed in as {profile} without a role"), session


def assume_role(config: dict, profile: str, role: str, mfa_code: str = ""):
    """Ask STS for temporary credentials of `role`, signed in as `profile`.

    The user's long-term keys are used only for this call. If an MFA code is
    given, STS checks it now; the trust policy of an "-mfa" role refuses the
    call without it. The returned session itself does not carry MFA info.

    Returns (Result, session). The session is None when STS refuses.
    """
    if mfa_code and not re.fullmatch(r"\d{6}", mfa_code):
        return Result(False, "The MFA code must be 6 digits.", "InvalidMFACode"), None

    params = {
        "RoleArn": config["roles"][role],
        "RoleSessionName": f"{profile}-demo",  # shows up in CloudTrail
        "DurationSeconds": SESSION_SECONDS,
    }
    if mfa_code:
        params["SerialNumber"] = config["admin_mfa_serial"]
        params["TokenCode"] = mfa_code

    try:
        sts = _user_session(config, profile).client("sts")
        creds = sts.assume_role(**params)["Credentials"]
    except AWS_ERRORS as e:
        return _from_error(e), None

    session = boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=config["region"],
    )
    # AWS returns UTC; show it in the computer's local time (Turkey on the demo laptop).
    expires = creds["Expiration"].astimezone().strftime("%H:%M")
    return Result(True, f"Temporary credentials valid until {expires}"), session


def whoami(session: boto3.Session) -> str:
    """ARN of the identity behind a session, e.g. assumed-role/iamdemo-analyst/mehmet-demo."""
    try:
        return session.client("sts").get_caller_identity()["Arn"]
    except AWS_ERRORS as e:
        return f"(identity unknown: {_from_error(e).error_code})"


# --- Step 2: S3 operations with the temporary credentials -------------------------

def run_s3(session, role, operation: str, bucket: str, key: str = "", text: str = "") -> Result:
    """Run one S3 operation. There is no permission check here: AWS decides.

    `role` is the assumed role (None without a role); it is used only to
    explain a deny, never to decide one.
    """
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
    except AWS_ERRORS as e:
        result = _from_error(e)
        # S3 may just say "Access Denied". If the role's policy has a Deny
        # statement covering this call, the deny is explicit (scenario 8a).
        if result.deny_type == "Implicit" and role:
            statements = matching_statements(role, S3_ACTIONS[operation], resource_arn(operation, bucket, key))
            if any(s.get("Effect") == "Deny" for s in statements):
                result.deny_type = "Explicit"
        return result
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
        payload = json.loads(resp["Payload"].read())
    except AWS_ERRORS as e:
        return _from_error(e)
    if payload.get("ok"):
        return Result(True, payload["message"], key=payload.get("key", ""))
    return _failure(payload.get("error_code", "Error"), payload.get("message", str(payload)))


# --- Explain the result with the policy -------------------------------------------

def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def matching_statements(role: str, action: str, resource_arn: str) -> list:
    """Statements of policies/<role>.json that cover this action on this resource.

    Used to show *why* AWS allowed or denied a call. Wildcards are matched
    like IAM does: "*" (any characters, also "/") and "?" (one character),
    e.g. "s3:*" or "arn:aws:s3:::iamdemo-????-dev/*".
    Conditions are NOT evaluated here; see condition_note().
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


def condition_note(statement: dict) -> str:
    """A short note for statements that apply only under a condition."""
    if "Condition" not in statement:
        return ""
    return "This statement applies only if its condition is met: " + json.dumps(statement["Condition"])


def resource_arn(operation: str, bucket: str, key: str) -> str:
    """ListBucket applies to the bucket ARN, object actions to bucket/key."""
    if operation == "List":
        return f"arn:aws:s3:::{bucket}"
    return f"arn:aws:s3:::{bucket}/{key}"


def has_policy_file(role: str) -> bool:
    return (POLICIES_DIR / f"{role}.json").exists()
