"""Reproduce the four fixed ASC examples in the Windows CPython control trial."""
import hashlib
import json
import platform
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.dev_windows_python import run_python_trial
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_arithmetic_examples import EXAMPLES, example_payload
from run_windows_job_trial import EXPECTED_CONTROLS, process_exit_readback, sha256
from validate_state import load


def check_receipt(row):
    """Check analytic values, fixed inputs, scoped holds and native observations.

    The returned process states are separate broker observations. A fixed case
    binds the broker's request bytes, as the child transmits only the result.
    """
    errors = []
    pid_states = {}

    def need(condition, label):
        if not condition:
            errors.append(label)

    need(row["scope"] == "WINDOWS_CPYTHON_ARITHMETIC_TRIAL", "scope")
    need(all(row[key] is False for key in ("windows_dispatch_enabled", "untrusted_execution", "production_enabled")),
         "dispatch holds")
    need(row["network"] == row["filesystem"] == "UNVERIFIED", "general I/O holds")
    if sys.platform != "win32":
        need((row["status"], row["code"]) == ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"), "platform denial")
        need(row["cases"] == [] and not row["stage_identity"], "no native work")
        return errors, pid_states

    need(row["status"] == "PASS", "completed Windows trial")
    need(row["backend"] == "CPYTHON_ASC_COMPUTE_TRUSTED", "backend")
    need(row["cleanup_completed"] is True, "profile and stage cleanup")
    stage = row["stage_identity"]
    need(bool(stage), "stage identity")
    if stage:
        need(stage.get("pre_launch_readback") is True and stage.get("post_run_readback") is True,
             "pre/post stage readback")
        hashes = stage["files_sha256"]
        manifest = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
        need(stage["manifest_sha256"] == hashlib.sha256(manifest).hexdigest(), "stage digest")
    cases = row["cases"]
    names = [example[0].split(".")[-1] for example in EXAMPLES]
    need([case["case"] for case in cases] == names, "four distinct fixed cases")
    for case, (capability, left, right, expected) in zip(cases, EXAMPLES):
        name = capability.split(".")[-1]
        need(case["status"] == "PASS", name + " completed")
        if case["status"] != "PASS":
            continue
        payload = example_payload(capability, left, right)
        need(case["observed"] == case["expected"] == expected, name + " result")
        need(case["request_sha256"] == hashlib.sha256(payload).hexdigest(), name + " broker request bytes")
        need(case["worker_request_sha256"] is None, name + " child digest scope")
        need(case["checks"]["mathematical"] == "PASS", name + " mathematical check")
        usage, obs = case["usage"], case["observations"]
        pid = usage["worker_pid"]
        need(type(pid) is int and pid > 0 and obs["token_pid"] == obs["job_pid"] == pid, name + " PID")
        need(obs["token"] == {"is_appcontainer": True, "capability_count": 0, "package_sid_matches": True},
             name + " restricted token")
        need(obs["job_controls"] == EXPECTED_CONTROLS and obs["active_processes"] == 1, name + " job limits")
        for key in ("peak_process_memory_bytes", "peak_job_memory_bytes"):
            need(0 < usage[key] <= 134217728, name + " " + key)
        need(case["limits"]["wall_time_ms"] == 1000 and 0 < usage["execution_wall_ns"] <= 1_000_000_000
             and usage["wall_ns"] >= usage["execution_wall_ns"] and usage["worker_reaped"] is True,
             name + " deadline and cleanup")
        identity = case["identity"]
        need(identity["program_sha256"] == stage["files_sha256"]["python.exe"]
             and identity["stage_manifest_sha256"] == stage["manifest_sha256"], name + " image identity")
        state = process_exit_readback(pid)
        pid_states[name] = state
        need(state in ("PID_ABSENT", "PROCESS_SIGNALED"), name + " post-return process state")
    return errors, pid_states


def main():
    """Emit a revision-bound JSON receipt and fail if any applicable check fails."""
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_windows_python_trial.py")
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    revision = git(["rev-parse", "HEAD"])["value"]
    row = run_python_trial()
    try:
        errors, pid_states = check_receipt(row)
    except (KeyError, TypeError, ValueError) as failure:
        # Keep native diagnostics visible when an incomplete receipt fails validation.
        errors, pid_states = ["receipt structure: " + type(failure).__name__], {}
    if not re.fullmatch(r"[0-9a-f]{40}", revision or ""):
        errors.append("checkout revision unavailable")
    report = {
        "schema_version": 1, "scope": row["scope"], "checkout_revision": revision, "runtime": runtime,
        "platform": platform.system(), "runner_sha256": sha256(Path(__file__)),
        "supervisor_python_sha256": sha256(Path(sys.executable)), "trial": row,
        "criterion_status": "FAIL" if errors else "PASS",
        "criterion": "VERIFY_FIXED_WINDOWS_COMPUTATIONS" if sys.platform == "win32" else "VERIFY_PLATFORM_DENIAL",
        "post_return_process_state": pid_states, "failed_checks": errors,
    }
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    if errors:
        raise SystemExit("Fixed Windows CPython trial did not meet the recorded criteria")


if __name__ == "__main__":
    main()
