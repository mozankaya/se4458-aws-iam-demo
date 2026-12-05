"""Streamlit UI of the AWS IAM demo.

Step 1 (sidebar): sign in as a demo IAM user and assume a role with STS,
                  or continue without a role.
Step 2 (main):    try S3 operations with the temporary credentials, or
                  trigger the Lambda that uses its own service role.
Every attempt is logged so the audience can compare allowed and denied calls.

Run from the repository root:  streamlit run app/app.py
"""

import json
from datetime import datetime

import streamlit as st

import iam_demo

st.set_page_config(page_title="AWS IAM Demo", page_icon="🔐", layout="wide")

config = iam_demo.load_config()
if config is None:
    st.error("config.yaml is missing. Put it in the repository root; the format is in config.example.yaml.")
    st.stop()

state = st.session_state
state.setdefault("session", None)  # boto3 session (role or user's own keys)
state.setdefault("role", None)
state.setdefault("profile", None)
state.setdefault("identity", None)
state.setdefault("last_lambda_key", "")  # report written by the Lambda (scenario 3)
state.setdefault("log", [])

BUCKETS = {"dev": config["buckets"]["dev"], "reports": config["buckets"]["reports"]}


def show(result: iam_demo.Result) -> None:
    if result.ok:
        st.success(result.message)
    else:
        kind = f" · {result.deny_type} deny" if result.deny_type else ""
        st.error(f"**{result.error_code}**{kind}\n\n{result.message}")


def record(who: str, action: str, target: str, result: iam_demo.Result) -> None:
    show(result)
    state.log.insert(0, {
        "time": datetime.now().strftime("%H:%M:%S"),
        "who": who,
        "action": action,
        "target": target,
        "result": "✅ allowed" if result.ok else f"❌ {result.error_code}",
        "deny type": result.deny_type or "–",
    })


def actor() -> str:
    """Who is acting right now, for the activity log."""
    return f"{state.profile} as {state.role}" if state.role else f"{state.profile} (no role)"


def sign_in(session, profile: str, role) -> None:
    """Remember the new identity; on failure, sign out."""
    state.session, state.profile = session, profile
    state.role = role if session else None
    state.identity = iam_demo.whoami(session) if session else None


# --- Step 1: who am I? ---------------------------------------------------------

with st.sidebar:
    st.header("1. Sign in and assume a role")
    profile = st.selectbox("IAM user (AWS CLI profile)", config["profiles"])
    role = st.selectbox("Role to assume", list(config["roles"]))
    mfa_code = ""
    if iam_demo.needs_mfa(role):
        # The role's trust policy requires MFA; leave empty to see the deny.
        mfa_code = st.text_input("MFA code (this role requires MFA)", max_chars=6).strip()

    if st.button("Assume role", type="primary", width="stretch"):
        result, session = iam_demo.assume_role(config, profile, role, mfa_code)
        sign_in(session, profile, role)
        label = "sts:AssumeRole" + (" + MFA" if mfa_code else "")
        record(profile, label, role, result)

    if st.button("Continue without a role", width="stretch"):
        # The user's own keys only: shows that the user alone has no S3 access.
        result, session = iam_demo.sign_in_without_role(config, profile)
        sign_in(session, profile, None)
        if not result.ok:
            record(profile, "sign in (no role)", profile, result)

    st.divider()
    if state.session:
        st.caption("Current identity")
        st.code(state.identity, language=None)
    else:
        st.caption("Not signed in yet.")


st.title("🔐 AWS IAM Demo – Secure Company File Store")
st.caption("Each role can do only what its policy allows. Everything else is denied by default.")

tab_lambda, tab_s3, tab_log = st.tabs(["Service role (Lambda)", "S3 operations", "Activity log"])

# --- Service role: the Lambda --------------------------------------------------------

with tab_lambda:
    st.write(
        "The report generator Lambda has **no keys in its code**. "
        "It can write only where its own role allows: the **reports** bucket. "
        "It is triggered with the **developer** role."
    )
    if not state.session:
        st.info("Assume a role in the sidebar first.")
    else:
        target = st.radio("Ask the Lambda to write to", list(BUCKETS), horizontal=True, key="lambda_bucket")
        if st.button("Invoke Lambda", type="primary"):
            result = iam_demo.invoke_report_lambda(state.session, config, BUCKETS[target])
            if result.key:
                state.last_lambda_key = result.key
            record(f"Lambda (triggered by {actor()})", "s3:PutObject", target, result)

# --- S3 with the assumed role ------------------------------------------------------

with tab_s3:
    if not state.session:
        st.info("Assume a role in the sidebar first.")
    else:
        if state.role:
            st.write(f"Acting as the **{state.role}** role (signed in as `{state.profile}`).")
        else:
            st.write(f"Acting as **`{state.profile}` without a role** (the user's own permissions only).")
        col1, col2 = st.columns(2)
        target = col1.radio("Bucket", list(BUCKETS), horizontal=True)
        operation = col2.radio("Operation", list(iam_demo.S3_ACTIONS), horizontal=True)

        # In reports, suggest the Lambda's last report (scenario 3).
        default_key = state.last_lambda_key if target == "reports" and state.last_lambda_key else "report.txt"
        key = "" if operation == "List" else st.text_input("Object key", value=default_key)
        text = st.text_area("File content", value="Hello from the IAM demo!") if operation == "Upload" else ""

        if st.button(f"Run {operation}", type="primary"):
            bucket = BUCKETS[target]
            action = iam_demo.S3_ACTIONS[operation]
            result = iam_demo.run_s3(state.session, state.role, operation, bucket, key, text)
            record(actor(), action, f"{target}/{key}", result)

            # Why? Show the statements of this role's policy that cover the call.
            if state.role and iam_demo.has_policy_file(state.role):
                arn = iam_demo.resource_arn(operation, bucket, key)
                statements = iam_demo.matching_statements(state.role, action, arn)
                st.caption(f"Statements in policies/{state.role}.json that cover {action} on {arn}")
                if not statements:
                    st.code("No statement covers this call → implicit deny", language=None)
                for stmt in statements:
                    st.code(json.dumps(stmt, indent=2), language="json")
                    note = iam_demo.condition_note(stmt)
                    if note:
                        st.caption(note)

# --- Activity log ---------------------------------------------------------------

with tab_log:
    if state.log:
        st.dataframe(state.log, hide_index=True)
        st.caption(
            "A denied AssumeRole also appears in CloudTrail → Event history (errorCode: AccessDenied). "
            "If it is not in eu-north-1, check us-east-1 too."
        )
    else:
        st.info("No calls yet.")
