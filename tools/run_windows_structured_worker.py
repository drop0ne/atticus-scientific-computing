"""Reproduce the reviewed Windows wire transfers and their resource outcomes."""
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import MAX_REQUEST_BYTES
from asc.dev_windows_transport import run_structured_trial, transport_request
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_arithmetic_examples import EXAMPLES, example_payload
from run_windows_job_trial import EXPECTED_CONTROLS, process_exit_readback, sha256
from validate_state import load


def control_errors(row, payload_size):
    """Check measured evidence independently of the worker's stated status."""
    obs, usage, mode = row["observations"], row["usage"], row["mode"]
    errors = []
    if not (row["cleanup_completed"] is True and obs.get("ready") is True
            and obs.get("active_processes_after") == 0 and usage["worker_reaped"] is True
            and obs.get("stage_pre_post_verified") is True):
        errors.append("worker or staging cleanup")
    pid = usage["worker_pid"]
    if (type(pid) is not int or pid <= 0 or obs.get("active_processes") != 1
            or obs.get("token_pid") != pid or obs.get("job_pid") != pid or obs.get("job_controls") != EXPECTED_CONTROLS
            or obs.get("token") != {"is_appcontainer": True, "package_sid_matches": True, "capability_count": 0}):
        errors.append("specific process token or job controls")
    for key in ("peak_process_memory_bytes", "peak_job_memory_bytes"):
        if not 0 < (usage.get(key) or 0) <= row["limits"]["memory_bytes"]:
            errors.append(key)
    if usage["output_bytes"] != usage.get("stdout_bytes", 0) + usage.get("stderr_bytes", 0):
        errors.append("aggregate output byte accounting")
    if usage["input_bytes"] != payload_size + 4:
        errors.append("framed input byte count")
    if not (obs.get("positive_before") is True and obs.get("positive_after") is True
            and obs.get("restricted_loopback_accepted") is False):
        errors.append("marker or loopback control")
    budget = row["limits"]["wall_time_ms"] * 1_000_000
    elapsed = usage.get("execution_wall_ns") or 0
    if mode == "arithmetic":
        if not 0 < elapsed <= budget or not 8 < usage["output_bytes"] <= row["limits"]["result_bytes"]:
            errors.append("completed execution budget or frame")
        child = obs.get("child_controls", {})
        if child.get("source_write_winerror") != 5 or child.get("marker_read_winerror") != 5:
            errors.append("explicit file access denial")
        network = (child.get("network_outcome"), child.get("network_winerror"))
        policy = obs.get("loopback_policy", {}).get("status")
        wait = network in (("WAIT_EXPIRED", None), ("WINSOCK_ERROR", 10060))
        audit = obs.get("loopback_audit", {})
        if network == ("WINSOCK_ERROR", 10013) and policy == "NOT_EXEMPT":
            expected = "IPV4_LOOPBACK_ACCESS_DENIED"
        elif wait and policy == "NOT_EXEMPT" and audit == {
            "status": "MATCHED", "event_id": 5157, "filter_origin": "AppContainer Loopback",
            "native_error": None, "policy_modified": False,
        }:
            expected = "IPV4_LOOPBACK_WFP_BLOCK_OBSERVED"
        else:
            expected = "HOLD_PENDING_EXPLICIT_DENIAL"
        if (not wait and network != ("WINSOCK_ERROR", 10013)) or row["network"] != expected:
            errors.append("unclassified native loopback observation")
    else:
        if obs.get("job_termination_requested") is not True:
            errors.append("job termination")
        if mode == "flood" and usage["output_bytes"] != row["limits"]["result_bytes"] + 1:
            errors.append("first excessive output byte")
        if mode == "wait" and elapsed < budget:
            errors.append("measured deadline")
    return errors


def main():
    """Run the bounded examples, publish operation-specific receipts and fail on disagreement."""
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_windows_structured_worker.py")
    windows = sys.platform == "win32"
    report = {
        "schema_version": 1, "scope": "WINDOWS_STRUCTURED_TRANSPORT_TRIAL",
        "platform": platform.system(), "runtime": verify_runtime(observed_runtime(), load("runtime.json")),
        "checkout_revision": git(["rev-parse", "HEAD"])["value"], "runner_sha256": sha256(Path(__file__)),
        "criterion": "VERIFY_STRUCTURED_WINDOWS_TRANSPORT" if windows else "VERIFY_PLATFORM_DENIAL",
        "runs": [],
    }
    requests = []
    for name, left, right, expected in EXAMPLES:
        body = example_payload(name, left, right)
        if name == "math.integer.gcd":
            # This case must exercise an actual maximum-size wire message.
            body += b" " * (MAX_REQUEST_BYTES - len(body))
        requests.append((name, "arithmetic", body, "SUCCESS", None, expected))
    # Compare the extra byte against the first (canonical add) transmission.
    name, _, body, status, code, expected = requests[0]
    requests.append((name + ".newline", "arithmetic", body + b"\n", status, code, expected))
    wide = {"type": "rational", "numerator": str(-(10**60 - 1) * (10**61 + 1)), "denominator": "2"}
    requests.extend([
        ("wide", "arithmetic", transport_request("wide"), "SUCCESS", None, wide),
        ("division by zero", "arithmetic", transport_request("division_zero"), "ERROR", "INVALID_OPERATION", None),
        ("overflow", "arithmetic", transport_request("overflow"), "ERROR", "OUTPUT_LIMIT_EXCEEDED", None),
        ("deadline", "wait", body, "ERROR", "DEADLINE_EXCEEDED", None),
        ("output flood", "flood", body, "ERROR", "OUTPUT_LIMIT_EXCEEDED", None),
        ("in-flight cancellation", "cancel-after-ready", body, "CANCELLED", "CANCELLED", None),
    ])
    errors = []
    for name, mode, payload, status, code, expected in requests:
        raw = run_structured_trial(payload, mode=mode)
        digest = hashlib.sha256(payload).hexdigest()
        pid = raw["usage"].get("worker_pid")
        checks = []
        if any(raw[key] is not False for key in ("production_enabled", "windows_dispatch_enabled", "untrusted_execution")):
            checks.append("scope was promoted")
        if raw["request_sha256"] != digest:
            checks.append("broker digest mismatch")
        process_state = None
        if windows:
            checks.extend(control_errors(raw, len(payload)))
            process_state = process_exit_readback(pid)
            if process_state not in ("PID_ABSENT", "PROCESS_SIGNALED"):
                checks.append("process cleanup unverified")
            if (raw["status"], raw["code"], raw["output"]) != (status, code, expected):
                checks.append("arithmetic or resource outcome")
            expected_digest = digest if mode == "arithmetic" else None
            math_status = "PASS" if status == "SUCCESS" else "NOT_RUN"
            if raw["worker_request_sha256"] != expected_digest or raw["checks"]["mathematical"] != math_status:
                checks.append("child digest or mathematical check")
        elif (raw["status"], raw["code"], pid, raw["worker_request_sha256"]) != ("UNAVAILABLE", "UNSUPPORTED_PLATFORM", None, None):
            checks.append("platform refusal")
        if checks:
            errors.append(name)
        report["runs"].append({"case": name, "mode": mode, "request_bytes": len(payload),
                                "expected_request_sha256": digest, "expected_output": expected, "expected_status": status, "expected_code": code,
                                "post_return_process_state": process_state, "receipt": raw,
                                "failed_checks": checks})
    report["criterion_status"] = "FAIL" if errors else "PASS"
    report["failed_cases"] = errors
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    if errors:
        raise SystemExit("Structured Windows worker criteria failed")


if __name__ == "__main__":
    main()
