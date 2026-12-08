"""Single-category audit setting, independent effective readback, and cleanup."""
from contextlib import ExitStack
import ctypes as ct
import threading
from unittest import TestCase
from unittest.mock import Mock, patch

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

    def test_each_native_setter_has_its_own_reverted_thread_token(self):
        for assigned in (True, False):
            with self.subTest(assigned=assigned):
                manager = object.__new__(audit._Audit)
                manager.privilege_windows = []
                manager.guid = audit._GUID.from_buffer_copy(audit._CONNECTION)
                manager.api, manager.kernel = Mock(), Mock()
                manager.kernel.GetCurrentThread.return_value = 17
                manager.kernel.CloseHandle.return_value = True
                state = {"error": 0, "impersonating": False}
                def open_token(thread, access, as_self, out):
                    if not state["impersonating"]:
                        state["error"] = 1008
                        return False
                    self.assertEqual(access, 0x28)
                    ct.cast(out, ct.POINTER(ct.c_void_p)).contents.value = 411
                    return True
                def adjust(token, disable_all, new_state, size, previous, length):
                    self.assertFalse(disable_all)
                    request = ct.cast(new_state, ct.POINTER(audit._TokenPrivileges)).contents
                    self.assertEqual((request.count, request.item.attributes), (1, 2))
                    state["error"] = 0 if assigned else 1300
                    return True
                def check(token, requested, out):
                    ct.cast(out, ct.POINTER(ct.c_int32)).contents.value = 1
                    return True
                def setter(policy, count):
                    actual = ct.cast(policy, ct.POINTER(audit._AuditPolicy)).contents
                    self.assertEqual((count, bytes(actual.subcategory), actual.flags), (1, audit._CONNECTION, 2))
                    self.assertTrue(state["impersonating"])
                    self.assertNotEqual(threading.get_ident(), main_thread)
                    return True
                manager.api.OpenThreadToken.side_effect = open_token
                manager.api.ImpersonateSelf.side_effect = lambda level: state.update(impersonating=True) or True
                manager.api.RevertToSelf.side_effect = lambda: state.update(impersonating=False) or True
                manager.api.AdjustTokenPrivileges.side_effect = adjust
                manager.api.PrivilegeCheck.side_effect = check
                manager.api.AuditSetSystemPolicy.side_effect = setter
                main_thread = threading.get_ident()
                with (patch.object(ct, "set_last_error", side_effect=lambda e: state.update(error=e), create=True),
                      patch.object(ct, "get_last_error", side_effect=lambda: state["error"], create=True)):
                    if assigned:
                        manager.set(2)
                    else:
                        with self.assertRaises(audit._CaptureError) as err:
                            manager.set(2)
                        self.assertEqual(err.exception.native_error, 1300)
                self.assertFalse(state["impersonating"])
                row, = manager.privilege_windows
                self.assertTrue(row["original_thread_token_absent"] and row["thread_token_restored"] and row["thread_finished"])
                self.assertEqual(row["enabled_verified"], assigned)
                self.assertEqual(manager.api.AuditSetSystemPolicy.call_count, int(assigned))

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
