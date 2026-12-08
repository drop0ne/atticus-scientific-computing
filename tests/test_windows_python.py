"""Independent end-to-end checks of the fixed Windows CPython arithmetic trial."""
import hashlib
import json
import os
import platform
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from asc import dev_windows_combined
from asc import dev_windows_python as trial

if __package__:
    from .test_windows_job_trial import assert_worker_exited
else:
    from test_windows_job_trial import assert_worker_exited


ROOT = Path(__file__).resolve().parents[1]
WINDOWS_X64 = sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")
# Hand-derived outgoing scalars and the native result-channel type tags.
EXPECTED = {"add": (1, 6, 1), "multiply": (-2, 3, 1), "divide": (-10, 3, 1), "gcd": (42, 1, 2)}


class TrialProtocolTests(unittest.TestCase):
    def test_no_caller_operands_or_executables(self):
        for parameters in ({"operands": [84, 30]}, {"executable": "other"}):
            with self.subTest(parameters=parameters), self.assertRaises(TypeError):
                trial.run_python_trial(**parameters)

    def test_unsupported_system_does_no_work(self):
        with patch.object(sys, "platform", "unsupported"):
            row = trial.run_python_trial()
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"))
        self.assertEqual(row["cases"], [])
        self.assertFalse(row["stage_identity"])
        self.assertIs(row["production_enabled"], False)
        self.assertIs(row["windows_dispatch_enabled"], False)


@unittest.skipUnless(WINDOWS_X64, "requires real Windows x64")
class WindowsPythonTrialTests(unittest.TestCase):
    def test_four_results_staged_image_and_per_process_limits(self):
        row = trial.run_python_trial()
        self.assertEqual(row["status"], "PASS", row)
        self.assertEqual(row["scope"], "WINDOWS_CPYTHON_ARITHMETIC_TRIAL")
        self.assertEqual(row["backend"], "CPYTHON_ASC_COMPUTE_TRUSTED")
        self.assertIs(row["cleanup_completed"], True)
        self.assertEqual((row["filesystem"], row["network"]), ("UNVERIFIED", "UNVERIFIED"))
        for hold in ("windows_dispatch_enabled", "untrusted_execution", "production_enabled"):
            self.assertIs(row[hold], False)
        stage = row["stage_identity"]
        self.assertIs(stage["pre_launch_readback"], True)
        self.assertIs(stage["post_run_readback"], True)
        with open(sys.executable, "rb") as host_python:
            python_digest = hashlib.file_digest(host_python, "sha256").hexdigest()
        hashes = stage["files_sha256"]
        self.assertEqual(hashes["python.exe"], python_digest)
        self.assertEqual(stage["file_count"], len(hashes))
        manifest = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(stage["manifest_sha256"], hashlib.sha256(manifest).hexdigest())
        with (Path(sys.base_prefix) / "python314.dll").open("rb") as library:
            self.assertEqual(hashes["python314.dll"], hashlib.file_digest(library, "sha256").hexdigest())
        for name in ("asc/dev_arithmetic.py", "asc/contracts.py", "asc/dev_windows_python_child.py"):
            self.assertEqual(hashes[name], hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
        for name in ("asc/dev_windows_python.py", "asc/dev_windows_python_child.py",
                     "asc/dev_windows_staging.py", "asc/dev_windows_arithmetic_check.py"):
            self.assertEqual(row["source_sha256"][name], hashlib.sha256((ROOT / name).read_bytes()).hexdigest())
        self.assertEqual([case["case"] for case in row["cases"]], list(EXPECTED))
        for case in row["cases"]:
            with self.subTest(operation=case["case"]):
                self.assertEqual(case["status"], "PASS", case)
                numerator, denominator, tag = EXPECTED[case["case"]]
                scalar = ({"type": "integer", "value": str(numerator)} if tag == 2 else
                          {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)})
                self.assertEqual(case["observed"], scalar)
                self.assertEqual(case["expected"], scalar)
                self.assertIsNone(case["worker_request_sha256"])
                self.assertEqual(case["limits"]["wall_time_ms"], 1000)
                self.assertEqual(case["limits"]["memory_bytes"], 128 * 1024 * 1024)
                self.assertEqual(case["checks"]["mathematical"], "PASS")
                usage, obs, identity = case["usage"], case["observations"], case["identity"]
                frame = (0x45 << 24) | ((numerator + 64) << 16) | (denominator << 8) | tag
                self.assertEqual(usage["exit_code"], frame)
                self.assertGreater(usage["execution_wall_ns"], 0)
                self.assertLessEqual(usage["execution_wall_ns"], 1_000_000_000)
                self.assertGreaterEqual(usage["wall_ns"], usage["execution_wall_ns"])
                pid = usage["worker_pid"]
                self.assertNotEqual(pid, os.getpid())
                self.assertEqual((obs["token_pid"], obs["job_pid"]), (pid, pid))
                self.assertEqual(obs["active_processes"], 1)
                self.assertEqual(obs["token"], {
                    "is_appcontainer": True, "package_sid_matches": True, "capability_count": 0,
                })
                self.assertEqual(identity["program_sha256"], python_digest)
                self.assertEqual(identity["stage_manifest_sha256"], stage["manifest_sha256"])
                self.assertIs(usage["worker_reaped"], True)
                assert_worker_exited(self, pid)

    def assert_closed(self, row, code):
        self.assertNotEqual(row["status"], "PASS", row)
        self.assertIs(row["windows_dispatch_enabled"], False)
        self.assertEqual(len(row["cases"]), 1, row)
        case = row["cases"][0]
        self.assertEqual((case["status"], case["code"]), ("UNAVAILABLE", code), case)
        self.assertIsNone(case["observed"])
        self.assertEqual(case["checks"]["mathematical"], "NOT_RUN")
        if case["usage"]["worker_pid"] is not None:
            assert_worker_exited(self, case["usage"]["worker_pid"])

    def test_failed_job_assignment_stops_before_math(self):
        with patch.object(trial.jobs, "_assign", side_effect=OSError("synthetic unavailable job")):
            self.assert_closed(trial.run_python_trial(), "CONTROL_UNAVAILABLE")

    def test_wrong_staged_process_image_stops_before_math(self):
        actual = dev_windows_combined._image_identity

        def wrong_digest(*args):
            pid, _digest = actual(*args)
            return pid, "0" * 64

        with patch.object(dev_windows_combined, "_image_identity", side_effect=wrong_digest):
            self.assert_closed(trial.run_python_trial(), "STAGED_PROGRAM_IDENTITY_MISMATCH")
