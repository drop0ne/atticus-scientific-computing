"""Measure the Windows candidate on an explicitly selected disposable host."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.contracts import ContractError, MAX_REQUEST_BYTES
from asc.dev_windows_audit_check import _restoration
from asc.dev_windows_default_check import assess_worker
from asc.dev_windows_failure_capture import AuditRestoreError, failure_audit_capture
from asc.dev_windows_telemetry_status import observe_telemetry_readiness
from asc.dev_windows_transport import CASES, transport_request
from check_runtime import observed_runtime, verify_runtime
from resume import git
from validate_state import load


def host():
    """Supply platform facts without hostnames, user identities or local paths."""
    return {"system": platform.system(), "machine": platform.machine(),
            "edition": platform.win32_edition() if sys.platform == "win32" else None,
            "build": sys.getwindowsversion().build if sys.platform == "win32" else None,
            "runner_image": safe_label("ImageOS"), "runner_image_version": safe_label("ImageVersion")}


def safe_label(key):
    value = os.environ.get(key, "")
    return value if re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", value) else None


def emit(data):
    print(json.dumps(data, ensure_ascii=True, separators=(",", ":"), sort_keys=True), flush=True)


@contextmanager
def audit_window(sensor):
    """Use pre-existing logging in an offline lab, or the dedicated hosted audit interval."""
    if os.environ.get("ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK") == "1" and os.environ.get("GITHUB_ACTIONS") != "true":
        def read():
            return observe_telemetry_readiness()["filtering_platform_connection"]
        sensor.update(mode="READ_ONLY", before=read(), write_attempted=False)
        try:
            yield sensor["before"]["failure_auditing_enabled"] is True
        finally:
            sensor["after"] = read()
        return
    with failure_audit_capture(hosted_audit=True, evidence=sensor) as active:
        yield active


def request_for(case, padded=False):
    payload = transport_request(case)
    if padded:
        payload += b" " * (MAX_REQUEST_BYTES - len(payload))
    return payload


def request_rejections(run):
    """These fixed inputs must be rejected before native staging."""
    rows = {}
    cases = {"malformed": b"{", "oversized": request_for("add", True) + b" ",
             "unsupported": transport_request("add").replace(b"math.rational.add", b"math.rational.pow"),
             "unauthorized": transport_request("add").replace(b'"numerator":"1"', b'"numerator":"7"', 1)}
    for name, payload in cases.items():
        try:
            run(payload, disposable_runner=True)
        except ContractError:
            rows[name] = "PASS"
        else:
            rows[name] = "FAIL"
    return rows


def measure_arithmetic(run, meta, strict):
    errors = []
    rejected = request_rejections(run)
    emit(dict(meta, kind="REQUEST_VALIDATION", cases=rejected))
    if "FAIL" in rejected.values():
        errors.append("reviewed input rejection")
    network_complete = True
    fixtures = [(case, False) for case in CASES] + [("add", True)]
    for index, (case, padded) in enumerate(fixtures):
        payload = request_for(case, padded)
        row = run(payload, disposable_runner=True)
        check = assess_worker(row, payload)
        obs = row.get("observations", {})
        net = obs.get("default_network", {})
        record = dict(meta, kind="ARITHMETIC", case=case, padded=padded, receipt=row, assessment=check)
        emit(record)
        if row["usage"].get("worker_pid") is None:
            errors.append(case + " failed before worker launch: " + str(row.get("code")))
            for pending, is_padded in fixtures[index + 1:]:
                emit(dict(meta, kind="UNEXECUTED_FIXTURE", case=pending, padded=is_padded, status="NOT_RUN",
                          reason="WORKER_SETUP_FAILED", setup_code=row.get("code")))
            return errors, False
        if (check["errors"] or check["filesystem"] != "PASS" or net.get("loopback_status") != "PASS"
                or net.get("mapped_loopback_status") != "PASS"):
            errors.append(case + " worker or filesystem/loopback verification")
        if net.get("routed_peer", {}).get("status") != "NOT_RUN" and net.get("routed_status") != "PASS":
            errors.append(case + " isolated-peer coverage incomplete")
        if check["network"] != "PASS":
            network_complete = False
            if strict:
                errors.append(case + " full network matrix")
        if any(c.get("status") == "FAIL" for c in net.get("cells", {}).values()):
            errors.append(case + " prohibited traffic or contradictory control")
    return errors, network_complete


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--disposable-runner", action="store_true", required=True)
    parser.add_argument("--section", choices=("arithmetic", "lifecycle"), required=True)
    parser.add_argument("--require-isolated-peer", action="store_true",
                        help="Require six isolated-peer cells in addition to the six loopback checks")
    args = parser.parse_args()
    meta = {"scope": "WINDOWS_DEFAULT_DENY_PROFILE_MEASUREMENT", "schema_version": 1,
            "section": args.section, "revision": git(["rev-parse", "HEAD"])["value"],
            "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "host": host(), "runtime": verify_runtime(observed_runtime(), load("runtime.json"))}
    sensor, errors, network_complete = {}, [], False
    from asc.dev_windows_control_filter import hosted_default_network_allowed
    if not hosted_default_network_allowed():
        emit(dict(meta, kind="SUMMARY", gate_status="UNAVAILABLE", code="DISPOSABLE_HOST_REQUIRED",
                  admission="HOLD", worker_started=False))
        return int(os.environ.get("GITHUB_JOB") == "windows-failure-audit" or args.require_isolated_peer)
    try:
        with audit_window(sensor) as active:
            if not active:
                errors.append("failure-audit acquisition")
            elif args.section == "arithmetic":
                from asc.dev_windows_default_worker import run_default_profile_trial
                failures, network_complete = measure_arithmetic(run_default_profile_trial, meta, args.require_isolated_peer)
                errors.extend(failures)
            else:
                from asc.dev_windows_default_lifecycle_trial import run_lifecycle_trial
                record = run_lifecycle_trial(disposable_runner=True)
                for case, receipt in record["cases"].items():
                    emit(dict(meta, kind="LIFECYCLE_CASE", case=case, receipt=receipt))
                emit(dict(meta, kind="LIFECYCLE", receipt={k:v for k,v in record.items() if k != "cases"}))
                if record.get("criterion_status") != "PASS":
                    errors.append("worker lifecycle")
    except AuditRestoreError as exc:
        errors.append(exc.operation)
    if sensor.get("mode") == "READ_ONLY":
        if sensor.get("before") != sensor.get("after") or sensor.get("write_attempted") is not False:
            errors.append("offline lab policy readback")
    elif sensor.get("status") == "RESTORED":
        _restoration(sensor, errors)
    else:
        errors.append("audit restoration")
    emit(dict(meta, kind="SUMMARY", audit=sensor, errors=errors, admission="HOLD",
              full_network="PASS" if network_complete else ("NOT_APPLICABLE" if args.section == "lifecycle" else "HOLD"),
              gate_status="FAIL" if errors else "PASS"))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
