"""Single-category audit setting, independent effective readback, and cleanup."""
from contextlib import ExitStack
from unittest import TestCase
from unittest.mock import patch

from asc import dev_windows_failure_capture as audit


class Policy:
    def __init__(self, baseline, *, normalized=False, deny=False):
        self.raw = baseline
        self.normalized, self.deny = normalized, deny
        self.writes = []
        self.suppress_failures = False
        self.ignore_rollback = False

    def system(self):
        return self.raw

    def effective(self):
        return self.raw & (1 if self.suppress_failures else 3)

    def set(self, flags):
        self.writes.append(flags)
        if self.deny:
            raise audit._CaptureError("AUDIT_SET", 5)
        if len(self.writes) == 1 or not self.ignore_rollback:
            self.raw = 0 if self.normalized and flags == 4 else flags


class AuditCaptureTests(TestCase):
    def context(self, api, row):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(audit, "_hosted", return_value=True))
        stack.enter_context(patch.dict(audit.os.environ, {"GITHUB_JOB": "windows-failure-audit"}))
        stack.enter_context(patch.object(audit, "_Audit", return_value=api))
        return audit.failure_audit_capture(hosted_audit=True, evidence=row)

    def test_wrong_job_cannot_even_read_system_policy(self):
        with (patch.object(audit, "_hosted", return_value=True), patch.dict(audit.os.environ, {"GITHUB_JOB": "foundation"}),
              patch.object(audit, "_Audit", side_effect=AssertionError("system policy accessed"))):
            row = {}
            with audit.failure_audit_capture(hosted_audit=True, evidence=row) as active:
                self.assertFalse(active)
            self.assertEqual(row["code"], "DEDICATED_HOSTED_JOB_REQUIRED")
            self.assertIsNone(row["baseline_flags"])

    def test_zero_baseline_and_both_documented_no_audit_readbacks(self):
        for canonicalize in (False, True):
            with self.subTest(canonicalize=canonicalize):
                api, row = Policy(0, normalized=canonicalize), {}
                with self.context(api, row) as active:
                    self.assertTrue(active)
                    self.assertEqual(row["active_effective_flags"], 2)
                self.assertEqual(api.writes, [2, 4])
                self.assertEqual(row["rollback_flags"], 4)
                self.assertEqual(row["restored_flags"], 0 if canonicalize else 4)
                self.assertIs(row["raw_restored"], canonicalize)
                self.assertIs(row["effective_restored"], True)
                self.assertTrue(row["cleanup_verified"])

    def test_success_preserved_on_worker_exception(self):
        api, row = Policy(1), {}
        with self.assertRaisesRegex(RuntimeError, "worker"):
            with self.context(api, row):
                raise RuntimeError("worker")
        self.assertEqual(api.writes, [3, 1])
        self.assertTrue(row["raw_restored"] and row["effective_restored"])
        self.assertEqual(row["status"], "RESTORED")

    def test_existing_failure_never_changes_configuration(self):
        for original in (2, 3):
            api, row = Policy(original), {}
            with self.context(api, row) as active:
                self.assertTrue(active)
            self.assertEqual(api.writes, [])
            self.assertIsNone(row["rollback_flags"])
            self.assertTrue(row["effective_restored"] and row["raw_restored"])

    def test_raw_failure_with_no_effective_failure_cannot_run_worker(self):
        api, row = Policy(4), {}
        api.suppress_failures = True
        with self.context(api, row) as active:
            self.assertFalse(active)
        self.assertEqual(row["code"], "AUDIT_ACTIVE_MISMATCH")
        self.assertTrue(row["cleanup_verified"])
        self.assertEqual(api.writes, [2, 4])

    def test_access_denial_and_failed_restore_are_separate(self):
        api, row = Policy(1, deny=True), {}
        with self.context(api, row) as active:
            self.assertFalse(active)
        self.assertEqual((row["code"], row["native_error"]), ("AUDIT_SET", 5))
        self.assertTrue(row["cleanup_verified"])
        api, row = Policy(1), {}
        api.ignore_rollback = True
        with self.assertRaisesRegex(audit.AuditRestoreError, "AUDIT_RESTORE_MISMATCH"):
            with self.context(api, row) as active:
                self.assertTrue(active)
        self.assertFalse(row["raw_restored"] or row["effective_restored"] or row["cleanup_verified"])

    def test_unknown_flags_do_not_grant_work_or_mutation(self):
        api, row = Policy(8), {}
        with self.context(api, row) as active:
            self.assertFalse(active)
        self.assertEqual(api.writes, [])
        self.assertEqual(row["code"], "AUDIT_FLAGS_UNKNOWN")
