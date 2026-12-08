"""Calibrate a fixed loopback block, then independently measure the arithmetic worker."""
import json
from pathlib import Path
import platform
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.dev_windows_block_control import run_block_control
from asc.dev_windows_calibration_check import assess_calibration
from asc.dev_windows_telemetry_status import observe_telemetry_readiness
from asc.dev_windows_transport import run_structured_trial, transport_request
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_windows_job_trial import sha256
from run_windows_network_probe import check_receipt
from validate_state import load


def main():
    """Print bounded public observations. A missing native record remains an evidence hold."""
    if sys.argv[1:] != ["--disposable-runner"]:
        raise SystemExit("Usage on a disposable runner: python tools/run_windows_calibrated_probe.py --disposable-runner")
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    readiness = observe_telemetry_readiness()
    calibration = run_block_control(disposable_runner=True)
    payload = transport_request("add")
    arithmetic = run_structured_trial(payload, mode="network")
    worker_errors = check_receipt(arithmetic, payload)
    assessment = assess_calibration(calibration, arithmetic)
    errors = assessment["errors"] + worker_errors
    report = {
        "schema_version": 1, "scope": "DISPOSABLE_WINDOWS_LOOPBACK_CALIBRATION",
        "platform": platform.system(), "runtime": runtime, "checkout_revision": git(["rev-parse", "HEAD"])["value"],
        "runner_sha256": sha256(Path(__file__)), "telemetry_readiness": readiness,
        "calibration": calibration, "calibration_assessment": assessment,
        "arithmetic_worker": arithmetic, "worker_errors": worker_errors,
        "criterion": "VERIFY_RECORDED_OBSERVATIONS" if sys.platform == "win32" else "VERIFY_PLATFORM_REFUSAL",
        "criterion_status": "FAIL" if errors else "PASS", "general_network_enforcement": "HOLD",
    }
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    if errors:
        raise SystemExit("Windows calibration or arithmetic evidence failed verification")


if __name__ == "__main__":
    main()
