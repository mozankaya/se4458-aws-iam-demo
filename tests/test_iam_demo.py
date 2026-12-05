"""Unit tests for app/iam_demo.py and lambda/handler.py. No AWS access needed.

AWS calls are faked with botocore's Stubber; policy checks use the real
files in policies/. Run from the repository root:

    python -m unittest discover tests
"""

import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path

# Never read the real ~/.aws files in tests.
os.environ["AWS_CONFIG_FILE"] = os.devnull
os.environ["AWS_SHARED_CREDENTIALS_FILE"] = os.devnull
os.environ["AWS_DEFAULT_REGION"] = "eu-north-1"

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

import boto3  # noqa: E402
from botocore.response import StreamingBody  # noqa: E402
from botocore.stub import Stubber  # noqa: E402

import iam_demo  # noqa: E402

DEV = "iamdemo-ab12-dev"
REPORTS = "iamdemo-ab12-reports"
CONFIG = {
    "region": "eu-north-1",
    "buckets": {"dev": DEV, "reports": REPORTS},
    "roles": {
        "developer": "arn:aws:iam::123456789012:role/iamdemo-developer",
        "analyst": "arn:aws:iam::123456789012:role/iamdemo-analyst",
        "admin": "arn:aws:iam::123456789012:role/iamdemo-admin",
    },
    "admin_mfa_serial": "arn:aws:iam::123456789012:mfa/admin-user",
    "lambda_name": "iamdemo-report-generator",
    "profiles": ["ayse", "mehmet", "admin-user"],
}


def fake_client(service):
    return boto3.client(service, region_name="eu-north-1",
                        aws_access_key_id="testing", aws_secret_access_key="testing")


class FakeSession:
    """Stands in for a boto3 Session and hands out one stubbed client."""

    def __init__(self, client):
        self._client = client

    def client(self, service):
        return self._client


class DenyClassificationTest(unittest.TestCase):
    def test_message_with_explicit_deny(self):
        r = iam_demo._failure("AccessDenied", "... with an explicit deny in an identity-based policy")
        self.assertEqual(r.deny_type, "Explicit")

    def test_message_without_explicit_deny(self):
        r = iam_demo._failure("AccessDenied", "Access Denied")
        self.assertEqual(r.deny_type, "Implicit")

    def test_expired_token_message(self):
        r = iam_demo._failure("ExpiredToken", "The provided token has expired.")
        self.assertIn("assume the role again", r.message)
        self.assertEqual(r.deny_type, "")

    def _denied_s3(self, role, operation, bucket, key):
        s3 = fake_client("s3")
        method = {"Upload": "put_object", "Delete": "delete_object", "Read": "get_object"}[operation]
        with Stubber(s3) as stub:
            stub.add_client_error(method, service_error_code="AccessDenied",
                                  service_message="Access Denied", http_status_code=403)
            return iam_demo.run_s3(FakeSession(s3), role, operation, bucket, key, "x")

    def test_admin_delete_without_mfa_is_explicit_from_policy_file(self):
        # S3 says only "Access Denied"; admin.json has DenyDeleteWithoutMFA.
        r = self._denied_s3("admin", "Delete", DEV, "report.txt")
        self.assertEqual((r.ok, r.error_code, r.deny_type), (False, "AccessDenied", "Explicit"))

    def test_analyst_upload_is_implicit(self):
        r = self._denied_s3("analyst", "Upload", REPORTS, "x.txt")
        self.assertEqual(r.deny_type, "Implicit")

    def test_developer_read_reports_is_implicit(self):
        r = self._denied_s3("developer", "Read", REPORTS, "report.txt")
        self.assertEqual(r.deny_type, "Implicit")

    def test_no_role_is_implicit(self):
        r = self._denied_s3(None, "Read", DEV, "report.txt")
        self.assertEqual(r.deny_type, "Implicit")


class PolicyMatchingTest(unittest.TestCase):
    """Uses the real policies/*.json files, checked by effect (Allow/Deny)
    rather than by Sid, so wording changes in the policies do not break it."""

    def effects(self, role, action, arn):
        return {s["Effect"] for s in iam_demo.matching_statements(role, action, arn)}

    def test_role_table(self):
        allow, deny, none = {"Allow"}, {"Deny"}, set()
        cases = [
            ("developer", "s3:ListBucket", f"arn:aws:s3:::{DEV}", allow),
            ("developer", "s3:PutObject", f"arn:aws:s3:::{DEV}/report.txt", allow),
            ("developer", "s3:DeleteObject", f"arn:aws:s3:::{DEV}/report.txt", none),
            ("developer", "s3:GetObject", f"arn:aws:s3:::{REPORTS}/report.txt", none),
            ("analyst", "s3:GetObject", f"arn:aws:s3:::{REPORTS}/r.txt", allow),
            ("analyst", "s3:PutObject", f"arn:aws:s3:::{REPORTS}/r.txt", none),
        ]
        for role, action, arn, expected in cases:
            with self.subTest(role=role, action=action, arn=arn):
                self.assertEqual(self.effects(role, action, arn), expected)

    def test_admin_delete_has_a_deny(self):
        # Scenario 8a: whatever else admin.json allows, a Deny covers delete.
        self.assertIn("Deny", self.effects("admin", "s3:DeleteObject", f"arn:aws:s3:::{DEV}/report.txt"))

    @unittest.skipUnless(iam_demo.has_policy_file("admin-mfa"), "policies/admin-mfa.json not merged yet")
    def test_admin_mfa_delete_is_allowed(self):
        # Scenario 8b: the admin-mfa role may delete; MFA is enforced by its trust policy.
        self.assertEqual(self.effects("admin-mfa", "s3:DeleteObject", f"arn:aws:s3:::{DEV}/report.txt"), {"Allow"})

    def test_no_cross_bucket_match(self):
        # IAM's * also matches "/": the ???? suffix keeps each pattern in its bucket.
        self.assertEqual(self.effects("developer", "s3:GetObject", f"arn:aws:s3:::{REPORTS}/q4-dev/n.txt"), set())
        self.assertEqual(self.effects("analyst", "s3:GetObject", f"arn:aws:s3:::{DEV}/old-reports/a.txt"), set())

    def test_lambda_invoke_for_developer(self):
        arn = "arn:aws:lambda:eu-north-1:123456789012:function:iamdemo-report-generator"
        self.assertEqual(self.effects("developer", "lambda:InvokeFunction", arn), {"Allow"})

    def test_condition_note(self):
        stmt = {"Effect": "Deny", "Condition": {"Bool": {"aws:SecureTransport": "false"}}}
        self.assertIn("SecureTransport", iam_demo.condition_note(stmt))
        self.assertEqual(iam_demo.condition_note({"Effect": "Allow"}), "")

    def test_needs_mfa(self):
        self.assertTrue(iam_demo.needs_mfa("admin-mfa"))
        self.assertFalse(iam_demo.needs_mfa("admin"))


class ErrorHandlingTest(unittest.TestCase):
    def test_unknown_profile_returns_result(self):
        result, session = iam_demo.assume_role(CONFIG, "no-such-profile", "developer")
        self.assertIsNone(session)
        self.assertEqual(result.error_code, "ProfileNotFound")

    def test_unknown_profile_without_role(self):
        result, session = iam_demo.sign_in_without_role(CONFIG, "no-such-profile")
        self.assertIsNone(session)
        self.assertEqual(result.error_code, "ProfileNotFound")

    def test_bad_mfa_code_is_rejected_before_sts(self):
        # The profile does not exist: if STS were called, the error would be ProfileNotFound.
        for code in ["12ab56", "12345", "1234567"]:
            with self.subTest(code=code):
                result, session = iam_demo.assume_role(CONFIG, "no-such-profile", "admin", code)
                self.assertEqual(result.error_code, "InvalidMFACode")

    def test_whoami_never_raises(self):
        sts = fake_client("sts")
        with Stubber(sts) as stub:
            stub.add_client_error("get_caller_identity", service_error_code="ExpiredToken")
            self.assertIn("ExpiredToken", iam_demo.whoami(FakeSession(sts)))

    def test_missing_config_returns_none(self):
        original = iam_demo.CONFIG_PATH
        iam_demo.CONFIG_PATH = ROOT / "does-not-exist.yaml"
        try:
            self.assertIsNone(iam_demo.load_config())
        finally:
            iam_demo.CONFIG_PATH = original


class LambdaTest(unittest.TestCase):
    def test_invoke_returns_written_key(self):
        client = fake_client("lambda")
        data = json.dumps({"ok": True, "key": "auto-report-1.txt", "message": "Wrote it"}).encode()
        with Stubber(client) as stub:
            stub.add_response("invoke", {"StatusCode": 200,
                                         "Payload": StreamingBody(io.BytesIO(data), len(data))})
            r = iam_demo.invoke_report_lambda(FakeSession(client), CONFIG, REPORTS)
        self.assertEqual((r.ok, r.key), (True, "auto-report-1.txt"))

    def test_handler_returns_key_and_deny(self):
        spec = importlib.util.spec_from_file_location("handler", ROOT / "lambda" / "handler.py")
        handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(handler)
        handler.s3 = fake_client("s3")
        with Stubber(handler.s3) as stub:
            stub.add_response("put_object", {})
            ok = handler.handler({"bucket": REPORTS}, None)
            stub.add_client_error("put_object", service_error_code="AccessDenied")
            denied = handler.handler({"bucket": DEV}, None)
        self.assertTrue(ok["ok"])
        self.assertTrue(ok["key"].startswith("auto-report-"))
        self.assertEqual((denied["ok"], denied["error_code"]), (False, "AccessDenied"))


if __name__ == "__main__":
    unittest.main()
