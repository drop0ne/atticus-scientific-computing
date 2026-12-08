"""Measure two fixed IPv4 loopback flows without changing host network policy."""
import hashlib
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.dev_windows_transport import run_structured_trial, transport_request
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_windows_job_trial import EXPECTED_CONTROLS, process_exit_readback, sha256
from validate_state import load


def check_receipt(row, payload):
    """Fail a false attribution, missing control, or result accepted after actual access."""
    errors = []
    digest = hashlib.sha256(payload).hexdigest()
    if (row["request_sha256"] != digest or row["mode"] != "network" or row["case"] != "add"
            or any(row[key] is not False for key in ("production_enabled", "windows_dispatch_enabled", "untrusted_execution"))):
        errors.append("scope or request binding")
    obs, usage = row["observations"], row["usage"]
    if sys.platform != "win32":
        if (row["status"], row["code"], row["worker_request_sha256"], usage["worker_pid"]) != (
                "UNAVAILABLE", "UNSUPPORTED_PLATFORM", None, None):
            errors.append("unsupported host refusal")
        return errors
    pid = usage["worker_pid"]
    if (type(pid) is not int or obs.get("job_pid") != pid or obs.get("token_pid") != pid
            or obs.get("job_controls") != EXPECTED_CONTROLS or obs.get("active_processes") != 1
            or obs.get("token") != {"is_appcontainer": True, "package_sid_matches": True, "capability_count": 0}
            or not row["identity"] or obs.get("stage_pre_post_verified") is not True):
        errors.append("confined process identity, staging or job controls")
    if (usage["worker_reaped"] is not True or not row["cleanup_completed"] or obs.get("active_processes_after") != 0
            or process_exit_readback(pid) not in ("PID_ABSENT", "PROCESS_SIGNALED")):
        errors.append("process cleanup")
    if (usage["input_bytes"] != len(payload) + 4 or usage["output_bytes"] != usage["stdout_bytes"] + usage["stderr_bytes"]
            or not 8 < usage["output_bytes"] <= row["limits"]["result_bytes"]
            or not 0 < (usage.get("execution_wall_ns") or 0) <= row["limits"]["wall_time_ms"] * 1_000_000
            or any(not 0 < (usage.get(key) or 0) <= row["limits"]["memory_bytes"]
                   for key in ("peak_process_memory_bytes", "peak_job_memory_bytes"))):
        errors.append("bounded I/O, execution time or memory")
    probe = obs.get("network_probe", {})
    controls = obs.get("child_controls", {})
    if (not all(value is True for value in (obs.get("positive_before"), obs.get("positive_after"),
                                            probe.get("udp_positive_before"), probe.get("udp_positive_after")))
            or obs.get("loopback_policy", {}).get("status") != "NOT_EXEMPT"
            or controls.get("source_write_winerror") != 5 or controls.get("marker_read_winerror") != 5):
        errors.append("file, token policy or positive controls")
    udp = controls.get("udp_probe", {})
    for name, outcome, error, seen in (("tcp", controls.get("network_outcome"), controls.get("network_winerror"),
                                         obs.get("restricted_loopback_accepted")),
                                        ("udp", udp.get("outcome"), udp.get("winerror"), probe.get("udp_received"))):
        source = controls.get("tcp_source_port") if name == "tcp" else udp.get("source_port")
        phase = controls.get("tcp_phase") if name == "tcp" else udp.get("socket_phase")
        wfp = probe.get(name + "_wfp") or {}
        kind = wfp.get("event_type")
        flags = ("package_sid_matched", "app_id_matched", "flow_time_matched", "loopback")
        eligible = ((outcome in ("WAIT_EXPIRED", "SENT") and error is None)
                    or outcome == "WINSOCK_ERROR" and type(error) is int and error == 10060)
        if seen is True or outcome == "CONNECTED":
            expected = "CONFIRMED_DELIVERY"
        elif seen is not False:
            expected = "UNVERIFIED_CONTROL"
        elif (outcome == "WINSOCK_ERROR" and type(error) is int and error == 10013
              and phase == ("CONNECT" if name == "tcp" else "SEND")):
            expected = "WINSOCK_ACCESS_DENIED"
        elif (eligible and type(source) is int and 0 < source <= 65535
              and set(wfp) == set(flags) | {"status", "event_type", "policy_modified", "native_error"}
              and wfp["status"] == "MATCHED" and kind in ("CAPABILITY_DROP", "CLASSIFY_DROP")
              and all(wfp[key] is True for key in flags) and wfp["policy_modified"] is False
              and wfp["native_error"] is None):
            expected = "WFP_" + kind
        else:
            expected = "HOLD_PENDING_EXPLICIT_DENIAL"
        if probe.get(name) != expected:
            errors.append(name + " evidence classification")
    capability = controls.get("netiso_probe", {})
    rc, kind = capability.get("return_code"), capability.get("netiso_error")
    if type(rc) is int and rc == 0 and type(kind) is int:
        capability_status = ("NO_MISSING_CAPABILITY" if kind == 0 else
                             "MISSING_CAPABILITY" if kind in (1, 2, 3) else "UNKNOWN_ENUM")
    else:
        capability_status = "UNAVAILABLE"
    if capability.get("status") != capability_status:
        errors.append("address capability diagnosis")
    if "CONFIRMED_DELIVERY" in (probe.get("tcp"), probe.get("udp")):
        if (row["code"], row["output"], row["worker_request_sha256"]) != ("ACCESS_CONTROL_UNVERIFIED", None, None):
            errors.append("unexpected delivery accepted")
    elif ((row["status"], row["worker_request_sha256"], row["checks"]["mathematical"]) != ("SUCCESS", digest, "PASS")
          or row["output"] != {"type": "rational", "numerator": "1", "denominator": "6"}):
        errors.append("fixed arithmetic receipt")
    return errors


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_windows_network_probe.py")
    payload = transport_request("add")
    receipt = run_structured_trial(payload, mode="network")
    errors = check_receipt(receipt, payload)
    report = {"schema_version": 1, "scope": "FIXED_IPV4_LOOPBACK_NETWORK_DIAGNOSTIC",
              "platform": platform.system(), "runtime": verify_runtime(observed_runtime(), load("runtime.json")),
              "checkout_revision": git(["rev-parse", "HEAD"])["value"], "runner_sha256": sha256(Path(__file__)),
              "criterion": "VERIFY_RECORDED_NETWORK_OBSERVATIONS" if sys.platform == "win32" else "VERIFY_PLATFORM_DENIAL",
              "criterion_status": "FAIL" if errors else "PASS", "failed_checks": errors, "receipt": receipt,
              "general_network_enforcement": "HOLD"}
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    if errors:
        raise SystemExit("Fixed Windows network diagnostic criteria failed")


if __name__ == "__main__":
    main()
