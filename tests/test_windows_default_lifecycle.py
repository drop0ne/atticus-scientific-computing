"""Falsify guardian ordering, handle identity and crash recovery without changing host policy."""
from copy import deepcopy
from io import BytesIO
import json
import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from asc import dev_windows_appcontainer as container
from asc import dev_windows_default_lifecycle as lifecycle
from asc.dev_windows_default_lifecycle_trial import check_crash, check_lifetime, run_lifecycle_trial


def crash_fixture():
    ids = {"ipv4": 501, "ipv6": 502}
    events = ("ACTIVE_BEFORE_RESUME", "WORKER_READY", "SUPERVISOR_SIGNALED", "WORKER_SIGNALED", "JOB_EMPTY",
              "ACTIVE_AFTER_REAP", "FILTERS_REMOVED")
    guard = {"guardian_pid": 11, "supervisor_pid": 12, "worker_pid": 13, "live_filter_ids": ids,
             "post_reap_filter_ids": dict(ids), "events": [{"event": e, "monotonic_ns": i + 1} for i, e in enumerate(events)]}
    observer = {k: guard[k] for k in ("worker_pid", "supervisor_pid", "guardian_pid")}
    observer.update(supervisor_terminated_after_ready=True, supervisor_exit_code=1,
                    guardian_signaled_on_return=True, worker_signaled_on_return=True)
    policy = {"status": "REMOVED", "session_closed": True, "cleanup_verified": True,
              "filters": {k: {"filter_id": v, "readback_verified": True, "removal_verified": True} for k, v in ids.items()}}
    limit = 134217728
    job = {"active_process_limit": 1, "kill_on_job_close": True, "breakaway_allowed": False, "assignment_verified": True,
           "process_memory_limit_bytes": limit, "job_memory_limit_bytes": limit}
    row = {"lifecycle": guard, "cleanup_completed": True, "status": "CANCELLED", "code": "CANCELLED", "output": None,
           "filter_control": policy, "limits": {"memory_bytes": limit}, "observations": {
               "active_processes_after": 0, "job_pid": 13, "token_pid": 13, "job_controls": job},
           "usage":{"worker_pid": 13, "worker_reaped": True, "peak_job_memory_bytes": 1234, "peak_process_memory_bytes": 1200}}
    return {"observer": observer, "receipt": row}


class GuardianTests(TestCase):
    def test_reject_reordered_unbound_or_incomplete_crash_receipts(self):
        report = crash_fixture()
        self.assertTrue(check_crash(report))
        for key, value in (("worker_signaled_on_return", False), ("worker_pid", 14), ("supervisor_exit_code", 0),
                           ("supervisor_terminated_after_ready", False), ("guardian_signaled_on_return", False)):
            with self.subTest(key=key):
                bad = deepcopy(report)
                bad["observer"][key] = value
                self.assertFalse(check_crash(bad))
        good = report["receipt"]
        for path, value in (
            (("lifecycle", "post_reap_filter_ids"), {"ipv4": 501, "ipv6": 503}),
            (("filter_control", "filters", "ipv4", "readback_verified"), False),
            (("filter_control", "filters", "ipv6", "removal_verified"), False),
            (("observations", "active_processes_after"), False),
            (("observations", "active_processes_after"), 1),
            (("lifecycle", "guardian_pid"), 13), (("usage", "worker_reaped"), False),
            (("usage", "peak_job_memory_bytes"), 134217729),
            (("output",), {"type": "integer", "value": "0"}),
        ):
            bad = deepcopy(report)
            dest = bad["receipt"]
            for key in path[:-1]:
                dest = dest[key]
            dest[path[-1]] = value
            with self.subTest(path=path):
                self.assertFalse(check_crash(bad))
        for first, second in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)):
            bad = deepcopy(good)
            events = bad["lifecycle"]["events"]
            events[first]["event"], events[second]["event"] = events[second]["event"], events[first]["event"]
            self.assertFalse(check_lifetime(bad, reason="SUPERVISOR_SIGNALED"))

    def test_missing_live_rules_or_wrong_parent_prevents_admission(self):
        api, out = Mock(), Mock()
        api.GetProcessId.return_value = os.getppid() + 1
        with self.assertRaises(container._Unavailable):
            lifecycle.Guardian(api, 10, 20, out)
        api.GetProcessId.return_value = os.getppid()
        api.WaitForSingleObject.return_value = 258
        g = lifecycle.Guardian(api, 10, 20, out)
        for failure in (None, OSError("partial policy")):
            with patch.object(lifecycle, "verify_default_network_active", return_value=False, side_effect=failure):
                with self.assertRaises((container._Unavailable, OSError)):
                    g.before_resume(object(), {}, {"usage": {"worker_pid": 13}})
        self.assertIsNone(g.row)
        self.assertEqual(g.evidence["events"], [])
        out.assert_not_called()

    def test_guardian_checks_same_live_rules_after_process_and_job(self):
        api, notify = Mock(), Mock()
        api.GetProcessId.return_value = os.getppid()
        api.WaitForSingleObject.return_value = 258
        g = lifecycle.Guardian(api, 10, 20, notify)
        policy = crash_fixture()["receipt"]["filter_control"]
        policy["status"] = "ACTIVE"
        row = {"usage": {"worker_pid": 13}, "observations": {"ready": True}, "cleanup_completed": True}
        staged, native, proc = object(), object(), SimpleNamespace(pid=13,handle=14)
        with patch.object(lifecycle,"verify_default_network_active",return_value=True) as live:
            g.before_resume(staged, policy, row)
            self.assertFalse(g.is_set())
            api.WaitForSingleObject.side_effect = lambda handle, delay: 0 if handle in (10, 14) else 258
            self.assertTrue(g.is_set())
            notify.assert_called_once()
            with patch.object(lifecycle.jobs, "_query", return_value=SimpleNamespace(ActiveProcesses=0)):
                g.after_reap(staged, policy, api, native, proc, 15)
            self.assertEqual(live.call_args_list[0], live.call_args_list[1])
            self.assertEqual(live.call_count, 2)
        policy["status"] = "REMOVED"
        self.assertEqual([e["event"] for e in g.finish(row)["lifecycle"]["events"]],
                         ["ACTIVE_BEFORE_RESUME","WORKER_READY","SUPERVISOR_SIGNALED","WORKER_SIGNALED",
                          "JOB_EMPTY","ACTIVE_AFTER_REAP","FILTERS_REMOVED"])

    def test_quarantine_retains_policy_until_signaled_and_empty(self):
        api, notify = Mock(), Mock()
        api.GetProcessId.return_value = os.getppid()
        g = lifecycle.Guardian(api, 10, 20, notify)
        api.WaitForSingleObject.side_effect = [258, 0, 0]
        with patch.object(lifecycle.jobs, "_query", side_effect=[SimpleNamespace(ActiveProcesses=n) for n in (1, 1, 0)]), \
                patch.object(lifecycle.time, "sleep") as waits:
            g.ensure_stopped(api, object(), SimpleNamespace(handle=14), 15)
        notify.assert_called_once_with({"event":"QUARANTINE"})
        api.TerminateProcess.assert_called_once_with(14, 125)
        self.assertEqual(waits.call_count, 2)

    def test_bounded_response_and_unsupported_platform(self):
        frame = lambda obj: json.dumps(obj).encode()+b"\n"
        ready=Mock()
        self.assertEqual(lifecycle._records(BytesIO(frame({"event":"READY"})+frame({"event":"RESULT","row":{}})),ready), {})
        ready.assert_called_once()
        for data in (b"", b"x"*(lifecycle._MAX_MESSAGE+1), frame({"event":"QUARANTINE"}),
                     frame({"event":"READY"})+frame({"event":"READY"})):
            with self.assertRaises(container._Unavailable):
                lifecycle._records(BytesIO(data),Mock())
        with patch("sys.platform","linux"):
            self.assertEqual(run_lifecycle_trial(disposable_runner=True)["criterion_status"], "UNAVAILABLE")

    def test_prestart_crash_probe_waits_for_supervisor_natural_exit(self):
        process = Mock(pid=701)
        process.poll.return_value = process.wait.return_value = 0
        refused = {"status":"UNAVAILABLE", "code":"FILESYSTEM_PACKAGE_PATH_MISMATCH"}
        with patch.object(lifecycle, "hosted_default_network_allowed", return_value=True), \
                patch.object(lifecycle, "_api"), patch.object(lifecycle.subprocess, "Popen", return_value=process), \
                patch.object(lifecycle, "_records", return_value=refused):
            row = lifecycle.crash_trial_receipt()
        self.assertEqual(row["receipt"], refused)
        self.assertTrue(row["observer"]["supervisor_returned_after_guardian_wait"])
        self.assertFalse(row["observer"]["supervisor_terminated_after_ready"])
        process.wait.assert_called_once_with(timeout=10)
        process.kill.assert_not_called()

    def test_transport_exception_does_not_skip_later_native_cases(self):
        from asc import dev_windows_default_lifecycle_trial as trial
        row = {"status":"UNAVAILABLE","usage":{"worker_pid":None},"lifecycle":{"events":[]},
               "code":"FILESYSTEM_PACKAGE_PATH_MISMATCH"}
        with patch.object(trial.sys, "platform", "win32"), patch.object(trial.platform,"machine",return_value="AMD64"), \
                patch.object(trial, "hosted_default_network_allowed", return_value=True), \
                patch.object(trial, "crash_trial_receipt", side_effect=container._Unavailable("GUARDIAN_PRESTART_DENIED")), \
                patch.object(trial, "_launch_guardian", return_value=row), \
                patch("asc.dev_windows_default_worker.run_default_profile_trial", return_value=row) as run:
            result = trial.run_lifecycle_trial(disposable_runner=True)
        self.assertEqual(result["criterion_status"], "FAIL")
        self.assertEqual(len(result["cases"]), 8)
        self.assertEqual(run.call_count, 6)
        self.assertEqual(result["case_diagnostics"]["supervisor_crash"], {"outcome":"UNVERIFIED","code":"GUARDIAN_PRESTART_DENIED"})
        for name in ("caller_cancel", "wait", "flood", "memory", "output-at-limit", "output-over-limit", "fresh_recovery"):
            self.assertEqual(result["case_diagnostics"][name], {"outcome":"PRESTART_REFUSAL","code":"FILESYSTEM_PACKAGE_PATH_MISMATCH"})
