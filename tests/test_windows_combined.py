"""Independent checks of a single fixed Windows GCD and containment experiment."""
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import sys
import unittest
from unittest.mock import patch

from asc import dev_windows_appcontainer as appcontainer
from asc import dev_windows_combined as combined

if __package__:
    from .test_windows_job_trial import assert_worker_exited
else:
    from test_windows_job_trial import assert_worker_exited


WINDOWS_X64 = sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64") and struct.calcsize("P") == 8


def euclidean_gcd(a, b):
    """Compute an independent integer reference for the published input pair."""
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    return a


def assert_scope(test, row):
    test.assertEqual(row["scope"], "WINDOWS_COMBINED_GCD_TRIAL")
    test.assertIs(row["production_enabled"], False)
    test.assertIs(row["windows_dispatch_enabled"], False)
    test.assertEqual(row["network"], "UNVERIFIED")
    test.assertEqual(row["filesystem"], "UNVERIFIED")
    test.assertIs(row["untrusted_execution"], False)


class CombinedProtocolTests(unittest.TestCase):
    def test_only_fixed_implicit_inputs(self):
        with self.assertRaises(TypeError):
            combined.run_combined_trial((84, 30))
        with self.assertRaises(TypeError):
            combined.run_combined_trial(worker="other")

    def test_unsupported_platform_denies_before_native_setup(self):
        with patch.object(sys, "platform", "unsupported"):
            row = combined.run_combined_trial()
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"))
        assert_scope(self, row)
        self.assertEqual(row["observations"], {})
        self.assertIsNone(row["usage"]["worker_pid"])
        self.assertIsNone(row["observed"])
        self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")


@unittest.skipUnless(WINDOWS_X64, "native Windows x64 required for the combined trial")
class WindowsCombinedTests(unittest.TestCase):
    def test_fixed_gcd_and_same_process_observations(self):
        row = combined.run_combined_trial()
        self.assertEqual(row["status"], "PASS", row)
        assert_scope(self, row)
        print("Windows combined GCD trial " + json.dumps(row, sort_keys=True), flush=True)
        self.assertIsNone(row["code"])
        self.assertEqual(row["backend"], "WINDOWS_POWERSHELL_DOTNET_BIGINTEGER")
        self.assertEqual(row["inputs"], [84, 30])
        expected = euclidean_gcd(*row["inputs"])
        self.assertEqual((row["expected"], row["observed"]), (expected, expected))
        self.assertEqual(row["checks"], {
            "mathematical": "PASS", "numerical": "NOT_APPLICABLE",
            "physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE",
        })
        obs = row["observations"]
        usage = row["usage"]
        pid = usage["worker_pid"]
        self.assertIs(type(pid), int)
        self.assertGreater(pid, 0)
        self.assertNotEqual(pid, os.getpid())
        self.assertEqual((obs["job_pid"], obs["token_pid"]), (pid, pid))
        self.assertEqual(obs["active_processes"], 1)
        self.assertEqual(obs["token"], {
            "is_appcontainer": True, "package_sid_matches": True, "capability_count": 0,
        })
        limit = 128 * 1024 * 1024
        self.assertEqual(obs["job_controls"], {
            "assignment_verified": True, "kill_on_job_close": True,
            "active_process_limit": 1, "process_memory_limit_bytes": limit,
            "job_memory_limit_bytes": limit, "breakaway_allowed": False,
        })
        self.assertIs(obs["cleanup_completed"], True)
        self.assertIs(usage["worker_reaped"], True)
        self.assertEqual(usage["exit_code"], 0x47430000 + expected)
        assert_worker_exited(self, pid)
        self.assertGreater(usage["wall_ns"], 0)
        for field in ("peak_process_memory_bytes", "peak_job_memory_bytes"):
            self.assertGreater(usage[field], 0)
            self.assertLessEqual(usage[field], limit)

        identity = row["identity"]
        self.assertEqual(identity["broker_python_version"], platform.python_version())
        script_digest = hashlib.sha256(appcontainer._GCD_SCRIPT.encode("utf-8")).hexdigest()
        self.assertEqual(identity["script_sha256"], script_digest)
        program = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        with program.open("rb") as exe:
            self.assertEqual(identity["program_sha256"], hashlib.file_digest(exe, "sha256").hexdigest())
        root = Path(__file__).resolve().parents[1]
        files = ("asc/dev_windows_combined.py", "asc/dev_windows_job.py", "asc/dev_windows_appcontainer.py")
        for name in files:
            self.assertEqual(identity["source_sha256"][name], hashlib.sha256((root / name).read_bytes()).hexdigest())

    def test_missing_job_prevents_arithmetic(self):
        with patch.object(combined.jobs, "_assign", side_effect=OSError("synthetic unavailable job")):
            row = combined.run_combined_trial()
        assert_scope(self, row)
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "CONTROL_UNAVAILABLE"), row)
        self.assertIsNone(row["observed"])
        self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")
        if row["usage"]["worker_pid"] is not None:
            assert_worker_exited(self, row["usage"]["worker_pid"])

    def test_tagged_exit_alone_cannot_certify_execution(self):
        # Simulate an accidental early return from the launcher before callbacks.
        with patch.object(appcontainer, "_run_restricted", return_value=0x47430006):
            row = combined.run_combined_trial()
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "COMBINED_EVIDENCE_INCOMPLETE"), row)
        self.assertIsNone(row["observed"])
        self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")
        assert_scope(self, row)

    def test_wrong_result_preserves_math_failure(self):
        actual_run = appcontainer._run_restricted

        def change_output(*args, **kwargs):
            code = actual_run(*args, **kwargs)
            self.assertEqual(code, 0x47430006)
            return 0x47430007

        with patch.object(appcontainer, "_run_restricted", side_effect=change_output):
            row = combined.run_combined_trial()
        self.assertEqual((row["status"], row["code"]), ("FAIL", "GCD_MISMATCH"), row)
        self.assertEqual((row["observed"], row["checks"]["mathematical"]), (7, "FAIL"))
        assert_scope(self, row)
