"""Independent checks of the bounded Windows AppContainer experiment."""
import json
import platform
import sys
import unittest
from unittest.mock import patch

from asc.dev_windows_appcontainer import _assess, _decode_probe, run_appcontainer_trial


class AppContainerTests(unittest.TestCase):
    def test_only_explicit_access_denials_qualify(self):
        denied = _decode_probe(0x41020000 + 10013)
        self.assertEqual(denied["file"], "ACCESS_DENIED")
        self.assertEqual((denied["socket"], denied["winsock_error"]), ("WINSOCK_ERROR", 10013))
        self.assertEqual(_assess(denied, False, "NOT_EXEMPT")[0], "PASS")
        for policy in ("EXEMPT", "UNAVAILABLE"):
            with self.subTest(policy=policy):
                self.assertEqual(_assess(denied, False, policy), ("HOLD", "LOOPBACK_POLICY_UNCONFIRMED"))

    def test_wait_refusal_abort_and_native_timeout_remain_distinct(self):
        for native in (10060, 10061, 10053, 995):
            with self.subTest(native=native):
                row = _decode_probe(0x41020000 + native)
                self.assertEqual((row["socket"], row["winsock_error"]), ("WINSOCK_ERROR", native))
                self.assertEqual(_assess(row, False, "NOT_EXEMPT"), ("HOLD", "LOOPBACK_DENIAL_UNCONFIRMED"))
        for sent, outcome in ((65534, "WAIT_EXPIRED"), (65533, "OTHER_EXCEPTION")):
            row = _decode_probe(0x41020000 + sent)
            self.assertEqual((row["socket"], row["winsock_error"]), (outcome, None))
            self.assertEqual(_assess(row, False, "NOT_EXEMPT")[0], "HOLD")
        self.assertEqual(_assess(_decode_probe(1), False, "NOT_EXEMPT")[0], "UNAVAILABLE")

    def test_contrary_observation_overrides_denial(self):
        for code, accepted in ((0x41010000, False), (0x41010000 + 10013, False),
                               (0x41020000, False), (0x41020000 + 10013, True), (1, True)):
            with self.subTest(code=code, accepted=accepted):
                self.assertEqual(_assess(_decode_probe(code), accepted, "NOT_EXEMPT")[0], "FAIL")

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
    def test_native_token_file_and_loopback_observations(self):
        row = run_appcontainer_trial()
        print("Windows AppContainer trial " + json.dumps(row, sort_keys=True), flush=True)
        self.assertIn(row["status"], ("PASS", "HOLD"), row)
        self.assertEqual(row["observations"]["token"], {
            "is_appcontainer": True, "package_sid_matches": True, "capability_count": 0})
        self.assertEqual(row["observations"]["bootstrap_environment_keys"], [
            "ASC_MARKER", "ASC_PORT", "LOCALAPPDATA", "PSModulePath", "SystemRoot", "TEMP", "TMP", "windir",
        ])
        obs = row["observations"]
        for phase in ("positive_before", "positive_after"):
            self.assertIs(obs[phase]["passed"], True)
            self.assertIs(obs[phase]["listener_accepted"], True)
            self.assertEqual((obs[phase]["file"], obs[phase]["socket"]), ("READ_OK", "CONNECTED"))
        self.assertEqual(obs["loopback_policy"], {"status": "NOT_EXEMPT", "error": None})
        restricted = obs["restricted"]
        self.assertEqual(restricted["file"], "ACCESS_DENIED")
        self.assertIs(restricted["listener_accepted"], False)
        self.assertEqual(obs["connect_wait_ms"], 5000)
        if restricted["winsock_error"] == 10013:
            self.assertEqual((row["status"], row["code"]), ("PASS", "FILE_ACCESS_DENIED_AND_LOOPBACK_WSAEACCES"))
        else:
            self.assertIn(restricted["socket"], ("WINSOCK_ERROR", "WAIT_EXPIRED"))
            self.assertEqual((row["status"], row["code"]), ("HOLD", "LOOPBACK_DENIAL_UNCONFIRMED"))
        self.assertIs(row["observations"]["cleanup_completed"], True)
        self.assertIs(row["production_enabled"], False)
        self.assertIs(row["untrusted_execution"], False)
