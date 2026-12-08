"""Measure exact filtering events for one actual AppContainer arithmetic worker."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.dev_windows_control_filter import hosted_worker_filter_allowed
from asc.dev_windows_failure_capture import AuditRestoreError, failure_audit_capture
from asc.dev_windows_filtered_check import assess_filtered_trial
from asc.dev_windows_transport import run_filtered_arithmetic_trial
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_windows_job_trial import sha256
from validate_state import load


def measure():
    """Execute only the fixed add in the dedicated job, then verify audit restoration."""
    row = {"scope": "FIXED_FILTERED_ARITHMETIC_TRIAL", "requested": True, "code": None,
           "sensor": None, "arithmetic_worker": None, "manager_error": None, "window_utc_ns": None,
           "acceptance_changed": False}
    if not hosted_worker_filter_allowed():
        row["code"] = "FILTER_HOST_UNAVAILABLE"
        return row
    sensor = row["sensor"] = {}
    try:
        with failure_audit_capture(hosted_audit=True, evidence=sensor) as active:
            if active:
                start = time.time_ns()
                try:
                    row["arithmetic_worker"] = run_filtered_arithmetic_trial(disposable_runner=True)
                finally:
                    row["window_utc_ns"] = [start, time.time_ns()]
            else:
                row["code"] = "AUDIT_UNAVAILABLE"
    except AuditRestoreError as exc:
        row["manager_error"] = {"operation": exc.operation, "native_error": exc.native_error}
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--disposable-filtered-worker", required=True, action="store_true",
                        help="Select the fixed, deliberately filtered worker trial")
    parser.parse_args()
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    row = measure()
    assessment = assess_filtered_trial(row)
    dedicated = os.environ.get("GITHUB_JOB") == "windows-failure-audit"
    failed = list(assessment["errors"])
    if dedicated and assessment["status"] != "VERIFIED_FILTERED_WORKER":
        failed.append("dedicated trial requires event 5157 for both installed worker filter IDs")
    report = {"schema_version": 1, "checkout_revision": git(["rev-parse", "HEAD"])["value"],
              "runner_sha256": sha256(Path(__file__)), "runtime": runtime,
              "trial": row, "assessment": assessment, "gate_status": "FAIL" if failed else "PASS",
              "failed_checks": failed}
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    if failed:
        raise SystemExit("Filtered worker observations failed verification")


if __name__ == "__main__":
    main()
