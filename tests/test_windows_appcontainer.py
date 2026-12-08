"""Independent checks of the bounded Windows AppContainer experiment."""
import json
import platform
import sys
import unittest
from unittest.mock import patch

from asc.dev_windows_appcontainer import _assess, run_appcontainer_trial


class AppContainerTests(unittest.TestCase):
    def test_only_explicit_denials_qualify(self):
        # Fixed probe records 80 + 4 * file disposition + socket disposition.
        # 0 = inconclusive, 1 = accessible, 2 = explicit Windows denial.
        self.assertEqual(_assess(90, False)[0], "PASS")
        for code in (1, 0xc0000135, 80, 82, 88, 91):
            with self.subTest(code=code):
                self.assertEqual(_assess(code, False)[0], "UNAVAILABLE")

    def test_contrary_observation_overrides_denial(self):
        for code, accepted in ((85, True), (86, False), (89, False), (90, True), (1, True)):
            with self.subTest(code=code, accepted=accepted):
                self.assertEqual(_assess(code, accepted)[0], "FAIL")

    def test_unavailable_platform_creates_no_native_resources(self):
        with patch.object(sys, "platform", "unsupported"), patch(
                "asc.dev_windows_appcontainer._WinAPI", side_effect=AssertionError):
            row = run_appcontainer_trial()
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"))
        self.assertFalse(row["observations"])
        self.assertIs(row["production_enabled"], False)
        self.assertIs(row["untrusted_execution"], False)

    @unittest.skipUnless(sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64"),
                         "Native AppContainer checks require Windows x64")
    def test_native_token_file_and_loopback_denial(self):
        row = run_appcontainer_trial()
        print("Windows AppContainer trial " + json.dumps(row, sort_keys=True), flush=True)
        self.assertEqual((row["status"], row["code"]), ("PASS", "FILE_ACCESS_DENIED_AND_LOOPBACK_WSAEACCES"), row)
        self.assertEqual(row["observations"]["token"], {
            "is_appcontainer": True, "package_sid_matches": True, "capability_count": 0})
        self.assertEqual(row["observations"]["bootstrap_environment_keys"], [
            "ASC_MARKER", "ASC_PORT", "LOCALAPPDATA", "PSModulePath", "SystemRoot", "TEMP", "TMP", "windir",
        ])
        self.assertEqual(row["observations"]["positive_exit_code"], 85)
        self.assertEqual(row["observations"]["restricted_exit_code"], 90)
        self.assertIs(row["observations"]["positive_loopback_accepted"], True)
        self.assertIs(row["observations"]["restricted_loopback_accepted"], False)
        self.assertIs(row["observations"]["cleanup_completed"], True)
        self.assertIs(row["production_enabled"], False)
        self.assertIs(row["untrusted_execution"], False)
