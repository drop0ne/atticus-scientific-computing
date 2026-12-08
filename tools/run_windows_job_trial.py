"""Emit one bounded receipt for fixed Windows Job Object control workloads."""
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.dev_windows_job import run_job_trial
from check_runtime import observed_runtime, verify_runtime
from resume import git
from validate_state import load


MIB = 1024 * 1024
OUTPUT_LIMIT = 65536
TIMEOUT_MS = 1000
EXPECTED_CONTROLS = {
    "assignment_verified": True, "kill_on_job_close": True, "active_process_limit": 1,
    "process_memory_limit_bytes": 128 * MIB, "job_memory_limit_bytes": 128 * MIB,
    "breakaway_allowed": False,
}
EXPECTED_OBSERVATIONS = {
    "membership": {"is_in_job": True, "active_processes": 1},
    "memory": {"allocation_denied": True, "requested_bytes": 256 * MIB},
    "descendant": {"creation_denied": True},
    "cleanup": {"kill_on_close_observed": True},
    "flood": {"output_ceiling_exceeded": True},
    "timeout": {"deadline_reached": True},
}
EXPECTED_ERRORS = {"memory": [8, 1455, 1816], "descendant": [5, 1816]}
USAGE_FIELDS = ("wall_ns", "worker_pid", "exit_code", "output_bytes",
                "peak_job_memory_bytes", "peak_process_memory_bytes")


def sha256(path):
    """Digest file bytes; never include interpreter or checkout paths in the receipt."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def matches(observed, expected):
    """Require a typed match. A boolean cannot supply an integer readback."""
    return all(type(observed.get(key)) is type(value) and observed[key] == value
               for key, value in expected.items())


def measurements(raw, keys):
    """Retain only the named numeric or boolean observations from a trial."""
    return {key: raw.get(key) if type(raw.get(key)) in (int, bool) else None for key in keys}


def process_exit_readback(pid):
    """Open only for synchronization; distinguish an exited/absent PID from a query failure."""
    import ctypes
    from ctypes import wintypes

    if type(pid) is not int or pid <= 0:
        return "NO_PID"
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return "PID_ABSENT" if ctypes.get_last_error() == 87 else "QUERY_FAILED"
    try:
        wait_result = kernel.WaitForSingleObject(handle, 0)
        return {0: "PROCESS_SIGNALED", 258: "PROCESS_RUNNING"}.get(wait_result, "QUERY_FAILED")
    finally:
        kernel.CloseHandle(handle)


def check_trial(workload, raw, windows):
    """Apply independent expected limits, outcomes and accounting criteria."""
    usage = measurements(raw["usage"], USAGE_FIELDS)
    controls = measurements(raw["controls"], EXPECTED_CONTROLS)
    expected = {"worker_reaped": True, **EXPECTED_OBSERVATIONS[workload]}
    observations = measurements(raw["observations"], [*expected, "native_error"])
    status, code = raw["status"], raw["code"]
    boundary = (
        raw["scope"] == "WINDOWS_JOB_OBJECT_TRIAL" and raw["workload"] == workload
        and raw["production_enabled"] is False and raw["arithmetic_enabled"] is False
        and raw["filesystem"] == "UNVERIFIED" and raw["network"] == "UNVERIFIED"
    )
    exit_readback = None
    if windows:
        measured = (
            all(type(usage[key]) is int for key in USAGE_FIELDS)
            and usage["wall_ns"] > 0 and usage["worker_pid"] > 0
            and 0 < usage["peak_job_memory_bytes"] <= 128 * MIB
            and 0 < usage["peak_process_memory_bytes"] <= 128 * MIB
            and 0 <= usage["output_bytes"] <= OUTPUT_LIMIT + 1
        )
        if workload in ("membership", "memory", "descendant"):
            measured = measured and usage["exit_code"] == 0
        if workload in EXPECTED_ERRORS:
            measured = measured and type(observations["native_error"]) is int and (
                observations["native_error"] in EXPECTED_ERRORS[workload])
        if workload == "timeout":
            measured = measured and usage["wall_ns"] >= TIMEOUT_MS * 1_000_000
        if workload == "flood":
            measured = measured and usage["output_bytes"] == OUTPUT_LIMIT + 1
        if workload in ("cleanup", "flood", "timeout"):
            exit_readback = process_exit_readback(usage["worker_pid"])
            measured = measured and exit_readback in ("PID_ABSENT", "PROCESS_SIGNALED")
        passed = (boundary and status == "PASS" and code is None and measured
                  and matches(controls, EXPECTED_CONTROLS) and matches(observations, expected))
    else:
        passed = (boundary and status == "UNAVAILABLE" and code == "UNSUPPORTED_PLATFORM"
                  and raw["usage"].get("worker_pid") is None and not raw["controls"]
                  and not raw["observations"])
    return {
        "workload": workload, "status": status if status in ("PASS", "FAIL", "UNAVAILABLE") else "UNKNOWN",
        "code": code if code in (None, "UNSUPPORTED_PLATFORM", "UNSUPPORTED_RUNTIME",
                                 "CONTROL_UNAVAILABLE", "TRIAL_FAILED") else "UNKNOWN",
        "controls": controls if raw["controls"] else {}, "observations": observations if raw["observations"] else {},
        "usage": usage, "post_return_process_state": exit_readback, "criterion_status": "PASS" if passed else "FAIL",
    }


def main():
    """Run six fixed workloads; require Windows measurements or explicit non-Windows denial."""
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_windows_job_trial.py")
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    windows = sys.platform == "win32"
    sources = ("asc/dev_windows_job.py", "asc/dev_windows_child.py", "tools/run_windows_job_trial.py")
    report = {
        "schema_version": 1, "scope": "WINDOWS_JOB_OBJECT_TRIAL", "system": platform.system(),
        "runtime": runtime, "checkout_revision": git(["rev-parse", "HEAD"])["value"],
        "supervisor_python_sha256": sha256(Path(sys.executable)),
        "source_sha256": {name: sha256(ROOT / name) for name in sources},
        "criterion": "MEASURE_WINDOWS_JOB_CONTROLS" if windows else "DENY_UNSUPPORTED_PLATFORM",
        "production_enabled": False, "arithmetic_enabled": False,
        "filesystem": "UNVERIFIED", "network": "UNVERIFIED",
        "expected_controls": EXPECTED_CONTROLS, "expected_observations": EXPECTED_OBSERVATIONS,
        "expected_native_errors": EXPECTED_ERRORS, "output_limit_bytes": OUTPUT_LIMIT,
        "timeout_ms": TIMEOUT_MS, "trials": [],
    }
    if windows:
        version = sys.getwindowsversion()
        report["windows_version"] = [version.major, version.minor, version.build]
    for workload in EXPECTED_OBSERVATIONS:
        report["trials"].append(check_trial(workload, run_job_trial(workload), windows))
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    if any(row["criterion_status"] != "PASS" for row in report["trials"]):
        raise SystemExit("Windows Job Object trial did not meet the recorded criteria")


if __name__ == "__main__":
    main()
