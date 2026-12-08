"""Independent checks of the fixed Windows Job Object resource trial."""
import ctypes
import os
import platform
import sys
import sysconfig
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asc import dev_windows_job
from asc.dev_windows_job import run_job_trial


ROOT = Path(__file__).resolve().parents[1]
WINDOWS_X64 = (
    sys.platform == "win32"
    and platform.machine().lower() in ("amd64", "x86_64")
    and sys.maxsize > 2**32
)
PINNED = (
    platform.python_implementation() == "CPython"
    and platform.python_version() == (ROOT / ".python-version").read_text(encoding="ascii").strip()
    and sys.version_info.releaselevel == "final"
    and sysconfig.get_config_var("Py_GIL_DISABLED") in (None, 0, "0", "", False)
)
MEMORY_BYTES = 128 * 1024 * 1024


def assert_holds(test, row):
    test.assertEqual(row["scope"], "WINDOWS_JOB_OBJECT_TRIAL")
    test.assertIs(row["production_enabled"], False)
    test.assertIs(row["arithmetic_enabled"], False)
    test.assertEqual(row["filesystem"], "UNVERIFIED")
    test.assertEqual(row["network"], "UNVERIFIED")


def assert_worker_exited(test, pid):
    """Independently observe the process is signaled or its PID is already gone."""
    from ctypes import wintypes

    test.assertIs(type(pid), int)
    test.assertGreater(pid, 0)
    test.assertNotEqual(pid, os.getpid())
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    synchronize = 0x00100000
    handle = kernel.OpenProcess(synchronize, False, pid)
    if not handle:
        test.assertEqual(ctypes.get_last_error(), 87, "expected ERROR_INVALID_PARAMETER for a gone PID")
        return
    try:
        test.assertEqual(kernel.WaitForSingleObject(handle, 0), 0, "exited process handle must be signaled")
    finally:
        test.assertTrue(kernel.CloseHandle(handle))


class JobTrialProtocolTests(unittest.TestCase):
    def test_unknown_workloads_rejected(self):
        for kind in (None, "arithmetic", "not-a-probe", {"workload": "membership"}):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                run_job_trial(kind)

    @unittest.skipIf(WINDOWS_X64, "observes actual unsupported operating system or architecture")
    def test_non_windows_or_other_architecture_refuses_before_launch(self):
        row = run_job_trial("membership")
        self.assertEqual(row["status"], "UNAVAILABLE")
        self.assertEqual(row["code"], "UNSUPPORTED_PLATFORM")
        self.assertIsNone(row["usage"]["worker_pid"])
        self.assertEqual(row["controls"], {})
        self.assertEqual(row["observations"], {})
        assert_holds(self, row)


@unittest.skipUnless(WINDOWS_X64 and PINNED, "requires pinned Windows x64 CPython")
class WindowsJobTrialTests(unittest.TestCase):
    def check_trial(self, workload):
        start = time.monotonic_ns()
        row = run_job_trial(workload)
        elapsed = time.monotonic_ns() - start
        self.assertEqual(row["status"], "PASS", row)
        self.assertEqual(row["workload"], workload)
        assert_holds(self, row)
        controls = row["controls"]
        self.assertIs(controls["assignment_verified"], True)
        self.assertIs(controls["kill_on_job_close"], True)
        self.assertIs(controls["breakaway_allowed"], False)
        self.assertEqual(controls["active_process_limit"], 1)
        self.assertEqual(controls["process_memory_limit_bytes"], MEMORY_BYTES)
        self.assertEqual(controls["job_memory_limit_bytes"], MEMORY_BYTES)
        self.assertIs(row["observations"]["worker_reaped"], True)
        usage = row["usage"]
        self.assertGreater(usage["wall_ns"], 0)
        self.assertLessEqual(usage["wall_ns"], elapsed)
        self.assertIs(type(usage["exit_code"]), int)
        self.assertNotEqual(usage["exit_code"], 259, "STILL_ACTIVE is not an exit observation")
        self.assertGreater(usage["peak_process_memory_bytes"], 0)
        self.assertGreater(usage["peak_job_memory_bytes"], 0)
        self.assertLessEqual(usage["peak_process_memory_bytes"], MEMORY_BYTES)
        self.assertLessEqual(usage["peak_job_memory_bytes"], MEMORY_BYTES)
        assert_worker_exited(self, usage["worker_pid"])
        return row

    def test_missing_job_assignment_denies_trial_and_cleans_up(self):
        with patch.object(dev_windows_job, "_assign", side_effect=OSError("synthetic assignment failure")):
            row = run_job_trial("membership")
        self.assertEqual(row["status"], "UNAVAILABLE", row)
        self.assertEqual(row["code"], "CONTROL_UNAVAILABLE")
        self.assertEqual(row["controls"], {})
        self.assertNotIn("is_in_job", row["observations"])
        assert_holds(self, row)
        if row["usage"]["worker_pid"] is not None:
            assert_worker_exited(self, row["usage"]["worker_pid"])

    def test_membership_and_process_count(self):
        observations = self.check_trial("membership")["observations"]
        self.assertIs(observations["is_in_job"], True)
        self.assertEqual(observations["active_processes"], 1)

    def test_active_process_limit_denies_descendant(self):
        observations = self.check_trial("descendant")["observations"]
        self.assertIs(observations["creation_denied"], True)
        self.assertIn(observations["native_error"], {5, 1816})

    def test_allocation_larger_than_job_limit_is_denied(self):
        observations = self.check_trial("memory")["observations"]
        self.assertIs(observations["allocation_denied"], True)
        self.assertEqual(observations["requested_bytes"], 2 * MEMORY_BYTES)
        self.assertIn(observations["native_error"], {8, 1455, 1816})

    def test_closing_last_job_handle_terminates_worker(self):
        observations = self.check_trial("cleanup")["observations"]
        self.assertIs(observations["kill_on_close_observed"], True)

    def test_flood_stops_and_reaps_worker(self):
        row = self.check_trial("flood")
        self.assertIs(row["observations"]["output_ceiling_exceeded"], True)
        self.assertEqual(row["usage"]["output_bytes"], 65537)

    def test_timeout_reaps_worker(self):
        row = self.check_trial("timeout")
        self.assertIs(row["observations"]["deadline_reached"], True)
        self.assertGreaterEqual(row["usage"]["wall_ns"], 1_000_000_000)
