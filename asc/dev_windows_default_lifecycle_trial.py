"""Fixed probes for guardian survival, post-readiness cancellation and bounded resource failures."""
import ctypes as ct
import hashlib
import platform
import subprocess
import sys
import threading

from . import dev_windows_appcontainer as container
from .dev_windows_control_filter import hosted_default_network_allowed
from .dev_windows_default_lifecycle import _launch_guardian, crash_trial_receipt
from .dev_windows_transport import transport_request


def check_lifetime(row, *, reason=None):
    """Require ordered live native reads and identical V4/V6 IDs through empty Job accounting."""
    guard, controls = row.get("lifecycle", {}), row.get("filter_control", {})
    events = guard.get("events", [])
    if not isinstance(events, list) or not 4 <= len(events) <= 9 or any(type(v) is not dict for v in events):
        return False
    names = [v.get("event") for v in events]
    times = [v.get("monotonic_ns") for v in events]
    allowed = {"ACTIVE_BEFORE_RESUME", "WORKER_READY", "CANCELLATION_SIGNALED", "SUPERVISOR_SIGNALED",
               "WORKER_SIGNALED", "JOB_EMPTY", "ACTIVE_AFTER_REAP", "FILTERS_REMOVED"}
    if (any(type(n) is not str or n not in allowed for n in names) or len(set(names)) != len(names)
            or any(type(t) is not int or t <= 0 for t in times) or times != sorted(times)):
        return False
    signals = [name for name in names if name in ("SUPERVISOR_SIGNALED", "CANCELLATION_SIGNALED")]
    if signals != ([] if reason is None else [reason]):
        return False
    required = ["ACTIVE_BEFORE_RESUME"]
    if reason is not None:
        required += ["WORKER_READY", reason]
    required += ["WORKER_SIGNALED", "JOB_EMPTY", "ACTIVE_AFTER_REAP", "FILTERS_REMOVED"]
    if [v for v in names if v in required] != required or names[0] != required[0] or names[-1] != required[-1]:
        return False
    obs, usage = row.get("observations", {}), row.get("usage", {})
    if (obs.get("active_processes_after") != 0 or type(obs.get("active_processes_after")) is not int
            or usage.get("worker_reaped") is not True or row.get("cleanup_completed") is not True
            or controls.get("status") != "REMOVED" or controls.get("session_closed") is not True
            or controls.get("cleanup_verified") is not True):
        return False
    pids = [guard.get(key + "_pid") for key in ("guardian", "supervisor", "worker")]
    if (any(type(pid) is not int or pid < 1 for pid in pids) or len(set(pids)) != 3
            or pids[-1] != usage.get("worker_pid") or pids[-1] != obs.get("job_pid") or pids[-1] != obs.get("token_pid")):
        return False
    live, slots = guard.get("live_filter_ids"), controls.get("filters")
    if type(live) is not dict or set(live) != {"ipv4", "ipv6"} or type(slots) is not dict or set(slots) != set(live):
        return False
    if (any(type(i) is not int or not 0 < i < 2**64 for i in live.values()) or live["ipv4"] == live["ipv6"]
            or guard.get("post_reap_filter_ids") != live
            or any(type(v) is not int for v in guard["post_reap_filter_ids"].values())):
        return False
    return all(type(slots[k]) is dict and type(slots[k].get("filter_id")) is int and slots[k]["filter_id"] == live[k]
               and slots[k].get("readback_verified") is True and slots[k].get("removal_verified") is True
               for k in live)


def _resource_readback(row):
    """Require measured process and Job commit within the active limits for these staged workers."""
    usage, obs = row.get("usage", {}), row.get("observations", {})
    ceiling = row.get("limits", {}).get("memory_bytes")
    job = obs.get("job_controls", {})
    return (type(ceiling) is int and ceiling == 134217728
            and job.get("process_memory_limit_bytes") == job.get("job_memory_limit_bytes") == ceiling
            and job.get("breakaway_allowed") is False and job.get("active_process_limit") == 1
            and job.get("kill_on_job_close") is True and job.get("assignment_verified") is True
            and all(type(usage.get(k)) is int and 0 < usage[k] <= ceiling
                    for k in ("peak_process_memory_bytes", "peak_job_memory_bytes")))


def _failed_row(row, code, reason=None):
    expected = "CANCELLED" if code == "CANCELLED" else "ERROR"
    return (row.get("status") == expected and row.get("code") == code and row.get("output") is None
            and check_lifetime(row, reason=reason) and _resource_readback(row))


def check_crash(report):
    """Compare the external observer's three real process identities with the guardian's evidence."""
    observer, row = report.get("observer", {}), report.get("receipt", {})
    g = row.get("lifecycle", {})
    return (observer.get("supervisor_terminated_after_ready") is True
            and type(observer.get("supervisor_exit_code")) is int and observer["supervisor_exit_code"] != 0
            and observer.get("worker_signaled_on_return") is True and observer.get("guardian_signaled_on_return") is True
            and all(type(observer.get(k)) is int and observer[k] == g.get(k) for k in ("worker_pid", "supervisor_pid", "guardian_pid"))
            and _failed_row(row, "CANCELLED", "SUPERVISOR_SIGNALED"))


def run_lifecycle_trial(*, disposable_runner=False):
    """Run bounded local trials only inside the dedicated Windows job's existing audit interval."""
    result = {"recovery_output_release": "NOT_RUN", "schema_version": 1, "scope": "DISPOSABLE_DEFAULT_GUARDIAN_LIFECYCLE",
              "criterion_status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM", "cases": {},
              "checks": {}, "production_enabled": False, "general_windows_dispatch": False}
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or ct.sizeof(ct.c_void_p) != 8:
        return result
    if disposable_runner is not True or not hosted_default_network_allowed():
        result["code"] = "DISPOSABLE_DEFAULT_PROFILE_REQUIRED"
        return result
    from .dev_windows_default_worker import run_default_profile_trial
    payload = transport_request("add")
    digest = hashlib.sha256(payload).hexdigest()
    cases, checks = result["cases"], result["checks"]
    try:
        crash = cases["supervisor_crash"] = crash_trial_receipt()
        checks["supervisor_crash"] = check_crash(crash)
        cancellation = threading.Event()
        def cancel_after_ready(_):
            cancellation.set()
        row = cases["caller_cancel"] = _launch_guardian(payload, "wait", cancellation, on_ready=cancel_after_ready)
        checks["caller_cancel"] = _failed_row(row, "CANCELLED", "CANCELLATION_SIGNALED")
        for workload, code in (("wait", "DEADLINE_EXCEEDED"), ("flood", "OUTPUT_LIMIT_EXCEEDED"),
                               ("memory", "MEMORY_ALLOCATION_REFUSED")):
            row = cases[workload] = run_default_profile_trial(disposable_runner=True, workload=workload)
            checks[workload] = _failed_row(row, code)
            if workload == "memory":
                checks[workload] &= row["observations"].get("requested_allocation_bytes") == row["limits"]["memory_bytes"]
            elif workload == "flood":
                checks[workload] &= row["usage"].get("output_bytes") == row["limits"]["result_bytes"] + 1
            elif workload == "wait":
                checks[workload] &= row["observations"].get("job_termination_requested") is True
        for workload in ("output-at-limit", "output-over-limit"):
            row = cases[workload] = run_default_profile_trial(disposable_runner=True, workload=workload)
            at_limit = workload == "output-at-limit"
            expected = ("DIAGNOSTIC", "OUTPUT_AT_LIMIT_VERIFIED") if at_limit else ("ERROR", "OUTPUT_LIMIT_EXCEEDED")
            checks[workload] = ((row.get("status"), row.get("code")) == expected and row.get("output") is None
                                and row["usage"]["output_bytes"] == row["limits"]["result_bytes"] + int(not at_limit)
                                and row["usage"]["input_bytes"] == len(payload) + 8
                                and check_lifetime(row) and _resource_readback(row))
        row = cases["fresh_recovery"] = run_default_profile_trial(disposable_runner=True, workload="arithmetic")
        expected = {"type":"rational", "numerator":"1", "denominator":"6"}
        math = row.get("observations", {}).get("candidate_math", {})
        computed = math.get("status") == "PASS" and math.get("output") == expected and math.get("worker_request_sha256") == digest
        released = (row.get("status") == "SUCCESS" and row.get("checks", {}).get("mathematical") == "PASS"
                    and row.get("worker_request_sha256") == digest and row.get("output") == expected)
        held = (row.get("status") == "UNAVAILABLE" and row.get("code") == "DEFAULT_PROFILE_GATES_INCOMPLETE"
                and row.get("profile_status") in ("HOLD", "FAIL") and row.get("output") is None
                and row.get("worker_request_sha256") is None)
        checks["fresh_recovery"] = (computed and (released or held) and row.get("request_sha256") == digest
                                    and check_lifetime(row) and _resource_readback(row))
        result["recovery_output_release"] = "PASS" if released else row["profile_status"] if held else "FAIL"
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, container._Unavailable) as exc:
        result.update(criterion_status="FAIL", code=getattr(exc, "step", type(exc).__name__))
        return result
    result.update(criterion_status="PASS" if all(checks.values()) else "FAIL", code=None)
    return result
