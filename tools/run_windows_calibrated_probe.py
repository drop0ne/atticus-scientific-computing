"""Measure passive controls and, on an opted-in hosted runner, a second arithmetic trial."""
import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.dev_windows_audit_check import assess_audit_capture
from asc.dev_windows_block_control import run_block_control
from asc.dev_windows_calibration_check import assess_calibration, assess_capture
from asc.dev_windows_drop_capture import CaptureRestoreError, capability_drop_capture
from asc.dev_windows_failure_capture import AuditRestoreError, failure_audit_capture
from asc.dev_windows_telemetry_status import observe_telemetry_readiness
from asc.dev_windows_transport import run_structured_trial, transport_request
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_windows_job_trial import sha256
from run_windows_network_probe import check_receipt
from validate_state import load


def measure_capability_capture(requested, payload):
    """Bracket one fresh arithmetic worker with verified event collection on the hosted VM."""
    row = {
        "scope": "SECOND_UNFORCED_ARITHMETIC_TRIAL", "requested": requested,
        "sensor": None, "arithmetic_worker": None, "worker_errors": [], "manager_error": None,
        "flows": {"tcp": "NOT_RUN", "udp": "NOT_RUN"}, "window_utc_ns": None, "acceptance_changed": False,
    }
    if requested is not True:
        return row
    sensor = row["sensor"] = {}
    try:
        with capability_drop_capture(hosted_capture=True, evidence=sensor) as active:
            if active is True:
                start_ns = time.time_ns()
                try:
                    row["arithmetic_worker"] = run_structured_trial(payload, mode="network")
                finally:
                    row["window_utc_ns"] = [start_ns, time.time_ns()]
    except CaptureRestoreError as error:
        row["manager_error"] = {"operation": error.operation, "native_error": error.native_error}
    # Check evidence after leaving the recording window, including a worker whose
    # restoration failed. A matched flow cannot settle an outstanding cleanup error.
    receipt = row["arithmetic_worker"]
    if receipt is not None:
        row["worker_errors"] = check_receipt(receipt, payload)
        probe = receipt["observations"].get("network_probe", {})
        for protocol in row["flows"]:
            row["flows"][protocol] = probe.get(protocol, "UNVERIFIED_CONTROL")
    return row


def measure_failure_audit(requested, payload):
    """Run a fresh control and a separate unforced worker inside the dedicated audit interval."""
    row = {
        "scope": "HOSTED_FILTERING_FAILURE_AUDIT", "requested": requested, "sensor": None,
        "calibration": None, "calibration_assessment": None, "arithmetic_worker": None,
        "worker_errors": [], "manager_error": None, "window_utc_ns": None, "acceptance_changed": False,
    }
    if requested is not True:
        return row
    sensor = row["sensor"] = {}
    try:
        with failure_audit_capture(hosted_audit=True, evidence=sensor) as active:
            if active is True:
                start_ns = time.time_ns()
                try:
                    calibration = row["calibration"] = run_block_control(disposable_runner=True, wait_for_audit=True)
                    if calibration["cleanup_completed"] is True:
                        row["arithmetic_worker"] = run_structured_trial(payload, mode="network", audit_flows=True)
                    else:
                        row["worker_errors"].append("control filter cleanup unavailable before unforced audit worker")
                finally:
                    row["window_utc_ns"] = [start_ns, time.time_ns()]
    except AuditRestoreError as error:
        row["manager_error"] = {"operation": error.operation, "native_error": error.native_error}
    if row["arithmetic_worker"] is not None:
        row["worker_errors"].extend(check_receipt(row["arithmetic_worker"], payload))
        row["calibration_assessment"] = assess_calibration(row["calibration"], row["arithmetic_worker"])
    return row


def main():
    """Print bounded public observations. A missing native record remains an evidence hold."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--disposable-runner", action="store_true", required=True,
                        help="Select the disposable-runner experiment")
    parser.add_argument("--capture-capability-drops", action="store_true",
                        help="Measure a second trial during a temporary collection window on GitHub-hosted Windows")
    parser.add_argument("--capture-filtering-failures", action="store_true",
                        help="Audit a fresh control and worker in the dedicated disposable Windows CI job")
    options = parser.parse_args()
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    readiness = observe_telemetry_readiness()
    calibration = run_block_control(disposable_runner=True)
    payload = transport_request("add")
    arithmetic = run_structured_trial(payload, mode="network")
    worker_errors = check_receipt(arithmetic, payload)
    assessment = assess_calibration(calibration, arithmetic)
    capture = measure_capability_capture(options.capture_capability_drops, payload)
    capture["assessment"] = assess_capture(capture)
    failure_capture = measure_failure_audit(options.capture_filtering_failures, payload)
    failure_capture["assessment"] = assess_audit_capture(failure_capture)
    errors = assessment["errors"] + worker_errors + capture["worker_errors"] + capture["assessment"]["errors"]
    errors += failure_capture["worker_errors"] + failure_capture["assessment"]["errors"]
    if failure_capture["calibration_assessment"] is not None:
        errors += failure_capture["calibration_assessment"]["errors"]
    if capture["manager_error"] is not None:
        errors.append("capability-drop collection cleanup")
    if failure_capture["manager_error"] is not None:
        errors.append("filtering-connection failure audit restoration")
    hosted_windows = (sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS") == "true"
                      and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted")
    if hosted_windows and options.capture_capability_drops and capture["assessment"]["status"] != "RECORDED":
        errors.append("selected hosted capture did not complete its verified arithmetic trial")
    if hosted_windows and options.capture_filtering_failures:
        checked = failure_capture["assessment"]
        if checked["status"] != "RECORDED":
            errors.append("selected hosted failure audit did not complete its verified control and arithmetic trial")
        for protocol in ("tcp", "udp"):
            flow = checked["flows"].get(protocol, {})
            if flow.get("control_known_block_verified") is not True or flow.get("control_provider") != "MATCHED":
                errors.append(protocol + " deliberate block lacked an exact Security 5157 calibration match")
    report = {
        "schema_version": 1, "scope": "DISPOSABLE_WINDOWS_LOOPBACK_CALIBRATION",
        "platform": platform.system(), "runtime": runtime, "checkout_revision": git(["rev-parse", "HEAD"])["value"],
        "runner_sha256": sha256(Path(__file__)), "telemetry_readiness": readiness,
        "calibration": calibration, "calibration_assessment": assessment,
        "arithmetic_worker": arithmetic, "worker_errors": worker_errors,
        "capability_capture": capture, "failure_audit_capture": failure_capture,
        "criterion": "VERIFY_RECORDED_OBSERVATIONS" if sys.platform == "win32" else "VERIFY_PLATFORM_REFUSAL",
        "criterion_status": "FAIL" if errors else "PASS", "failed_checks": errors, "general_network_enforcement": "HOLD",
    }
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    if errors:
        raise SystemExit("Windows calibration or arithmetic evidence failed verification")


if __name__ == "__main__":
    main()
