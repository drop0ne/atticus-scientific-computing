"""Exercise the hosted-only setting lifecycle using a closed fake BFE option API."""
from unittest import TestCase
from unittest.mock import patch
from contextlib import ExitStack

from asc import dev_windows_drop_capture as capture


class OptionDouble:
    def __init__(self, collection=1, mask=0):
        self.collection, self.mask = collection, mask
        self.writes = []
        self.closed = False
        self.fail_after_first_write = False
        self.ignore_first_write = False
        self.ignore_restore = False

    def get(self, key):
        assert key in (0, 1)
        return self.collection if key == 0 else self.mask

    def set_keywords(self, mask):
        self.writes.append(mask)
        if not ((self.ignore_first_write and len(self.writes) == 1) or (self.ignore_restore and len(self.writes) == 2)):
            self.mask = mask
        if self.fail_after_first_write and len(self.writes) == 1:
            raise capture._CaptureError("ENGINE_SET_KEYWORDS", 5)

    def close(self):
        self.closed = True


class HostedCaptureTests(TestCase):
    def run_context(self, options, row):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(capture, "_hosted", return_value=True))
        stack.enter_context(patch.object(capture, "_Options", return_value=options))
        return capture.capability_drop_capture(hosted_capture=True, evidence=row)

    def test_ordinary_hosts_and_non_boolean_optins_never_open_engine(self):
        for switch in (False, True, 1, "1"):
            with self.subTest(switch=switch), patch.dict(capture.os.environ, {}, clear=True):
                with patch.object(capture, "_Options", side_effect=AssertionError("engine opened")):
                    row = {}
                    with capture.capability_drop_capture(hosted_capture=switch, evidence=row) as active:
                        self.assertFalse(active)
                    self.assertFalse(row["write_attempted"])
                    self.assertEqual(row["status"], "UNAVAILABLE")

    def test_github_guard_rejects_self_hosted_or_missing_workflow_marker(self):
        env = {"RUNNER_ENVIRONMENT": "github-hosted", "RUNNER_OS": "Windows", "GITHUB_ACTIONS": "true",
               "GITHUB_REPOSITORY": "drop0ne/atticus-scientific-computing", "ASC_DISPOSABLE_HOSTED_CAPTURE": "1"}
        with (patch.dict(capture.os.environ, env, clear=True), patch.object(capture.sys, "platform", "win32"),
              patch.object(capture.platform, "machine", return_value="AMD64"),
              patch.object(capture, "_pinned_runtime", return_value=True)):
            self.assertTrue(capture._hosted())
            for key, wrong in (("RUNNER_ENVIRONMENT", "self-hosted"), ("GITHUB_REPOSITORY", "example/other"),
                               ("RUNNER_OS", "Linux"), ("GITHUB_ACTIONS", ""), ("ASC_DISPOSABLE_HOSTED_CAPTURE", "")):
                with self.subTest(key=key), patch.dict(capture.os.environ, {key: wrong}):
                    self.assertFalse(capture._hosted())

    def test_add_one_bit_and_restore_on_workload_exception(self):
        options, row = OptionDouble(mask=0x31), {}
        with self.assertRaisesRegex(ValueError, "fake workload"):
            with self.run_context(options, row) as active:
                self.assertTrue(active)
                self.assertEqual(row["active_mask"], 0x35)
                raise ValueError("fake workload")
        self.assertEqual(options.writes, [0x35, 0x31])
        self.assertEqual((row["original_mask"], row["restored_mask"]), (0x31, 0x31))
        self.assertEqual((row["collection_before"], row["collection_after"]), (1, 1))
        self.assertTrue(row["cleanup_verified"] and row["session_closed"] and options.closed)

    def test_no_setting_write_for_preexisting_keyword_or_disabled_collection(self):
        for collection, mask, active_expected, code in ((1, 0x1c, True, None), (0, 0, False, "COLLECTION_DISABLED")):
            with self.subTest(collection=collection):
                options, row = OptionDouble(collection, mask), {}
                with self.run_context(options, row) as active:
                    self.assertIs(active, active_expected)
                self.assertEqual(row["code"], code)
                self.assertEqual(options.writes, [])
                self.assertFalse(row["write_attempted"])

    def test_server_applied_setting_then_returned_an_error(self):
        options, row = OptionDouble(mask=0x20), {}
        options.fail_after_first_write = True
        with self.run_context(options, row) as active:
            self.assertFalse(active)
        self.assertEqual(options.writes, [0x24, 0x20])
        self.assertEqual((row["code"], row["native_error"]), ("ENGINE_SET_KEYWORDS", 5))
        self.assertTrue(row["cleanup_verified"])
        self.assertFalse(row["change_applied"])

    def test_readback_mismatch_cannot_arm_and_failed_restoration_is_fatal(self):
        options, row = OptionDouble(), {}
        options.ignore_first_write = True
        with self.run_context(options, row) as active:
            self.assertFalse(active)
        self.assertEqual(row["code"], "ACTIVE_MASK_MISMATCH")
        options, row = OptionDouble(), {}
        options.ignore_restore = True
        with self.assertRaisesRegex(capture.CaptureRestoreError, "RESTORED_MASK_MISMATCH"):
            with self.run_context(options, row) as active:
                self.assertTrue(active)
        self.assertTrue(options.closed)
        self.assertFalse(row["cleanup_verified"])
        self.assertEqual(row["status"], "RESTORE_FAILED")

    def test_preserves_unrelated_concurrent_bit_and_reports_mismatch(self):
        options, row = OptionDouble(), {}
        with self.assertRaisesRegex(capture.CaptureRestoreError, "RESTORED_MASK_MISMATCH"):
            with self.run_context(options, row):
                options.mask |= 0x40
        self.assertEqual(options.writes, [0x04, 0x40])
        self.assertEqual(row["restored_mask"], 0x40)
        self.assertFalse(row["cleanup_verified"])
