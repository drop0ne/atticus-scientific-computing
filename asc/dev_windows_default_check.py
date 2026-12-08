"""Offline verification of one reviewed Windows default-deny arithmetic trial."""
import hashlib

from .contracts import decode_request
from .dev_windows_calibration_check import _digest, _integer, _job
from .dev_windows_transport import CASES, transport_request
from .dev_worker import _check_math


def check_identity_and_usage(row, payload, require_supervisor_replay):
    """Bind the same PID, image, zero-capability token, Job, and bounded byte streams."""
    obs, usage = row["observations"], row["usage"]
    pid = usage["worker_pid"]
    errors = []
    if (not _integer(pid, 1, 2**32 - 1) or not _integer(obs.get("job_pid"), pid, pid)
            or not _integer(obs.get("token_pid"), pid, pid) or not _job(obs.get("job_controls"))
            or not _integer(obs.get("active_processes"), 1, 1)):
        errors.append("worker PID or Job controls")
    token = obs.get("token", {})
    if (token.get("is_appcontainer") is not True or token.get("package_sid_matches") is not True
            or not _integer(token.get("capability_count"), 0, 0)):
        errors.append("AppContainer identity")
    identity = row.get("identity", {})
    if (identity.get("python_version") != "3.14.10" or not _digest(identity.get("program_sha256"))
            or not _digest(identity.get("stage_manifest_sha256")) or obs.get("stage_pre_post_verified") is not True):
        errors.append("worker executable or manifest")
    if (usage.get("worker_reaped") is not True or not _integer(usage.get("exit_code"), 0, 0)
            or not _integer(obs.get("active_processes_after"), 0, 0) or row.get("cleanup_completed") is not True):
        errors.append("process or resource cleanup")
    wanted = {"memory_bytes": 134217728, "wall_time_ms": 1000, "result_bytes": 65536}
    limits = row.get("limits", {})
    if set(limits) != set(wanted) or any(not _integer(limits[k], v, v) for k, v in wanted.items()):
        errors.append("reviewed resource ceilings")
    out, err = usage.get("stdout_bytes"), usage.get("stderr_bytes")
    if (not _integer(usage.get("input_bytes"), len(payload) + 4, len(payload) + 4)
            or not _integer(out, 9, 65536) or not _integer(err, 0, 65536)
            or not _integer(usage.get("output_bytes"), out + err, min(out + err, 65536))):
        errors.append("measured stream sizes")
    if (not _integer(usage.get("execution_wall_ns"), 1, 1_000_000_000)
            or not all(_integer(usage.get(k), 1, 134217728) for k in
                       ("peak_job_memory_bytes", "peak_process_memory_bytes"))):
        errors.append("measured wall time or commit charge")
    phases = ("setup_wall_ns", "wall_ns", "evidence_collection_wall_ns", "cleanup_wall_ns")
    if (any(type(usage.get(k)) is not int or usage[k] <= 0 for k in (*phases, "guardian_trial_wall_ns"))
            or sum(usage[k] for k in phases) > usage["guardian_trial_wall_ns"]
            or type(usage.get("execution_wall_ns")) is not int or usage["wall_ns"] < usage["execution_wall_ns"]):
        errors.append("guardian phase accounting")
    if require_supervisor_replay and (type(usage.get("supervisor_replay_wall_ns")) is not int
                                      or usage["supervisor_replay_wall_ns"] <= 0):
        errors.append("supervisor receipt replay timing")
    return errors


def check_candidate_math(row, payload):
    """Verify exact request bytes and mathematical result even when dispatch is held."""
    req = decode_request(payload)
    case = row.get("case")
    if case not in CASES or req != decode_request(transport_request(case)):
        return ["fixture identity"]
    candidate = row["observations"]["candidate_math"]
    digest = hashlib.sha256(payload).hexdigest()
    if row.get("request_sha256") != digest or candidate.get("worker_request_sha256") != digest:
        return ["child and broker request digests"]
    error = {"division_zero": "INVALID_OPERATION", "overflow": "OUTPUT_LIMIT_EXCEEDED"}.get(case)
    if error:
        valid = (candidate["status"] == "NOT_APPLICABLE" and candidate["code"] == error and candidate["output"] is None)
    else:
        valid = candidate["status"] == "PASS" and candidate["code"] is None and _check_math(req, candidate["output"])
    return [] if valid else ["independent arithmetic"]


def assess_worker(row, payload, *, require_supervisor_replay=True):
    """Recompute required component verdicts from their observations; do not promote admission."""
    result = {"status": "INVALID", "errors": [], "network": None, "filesystem": None,
              "mathematical": "NOT_RUN", "admission": "HOLD"}
    errors = result["errors"]
    try:
        if (row["scope"] != "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL" or row["schema_version"] != 1
                or row["mode"] != "arithmetic" or row["admission"] != "HOLD"
                or any(row[k] is not False for k in ("production_enabled", "untrusted_execution", "windows_dispatch_enabled"))):
            errors.append("trial scope or dispatch")
        errors.extend(check_identity_and_usage(row, payload, require_supervisor_replay))
        math_errors = check_candidate_math(row, payload)
        result["mathematical"] = "FAIL" if math_errors else row["observations"]["candidate_math"]["status"]
        errors.extend(math_errors)
        obs = row["observations"]
        policy, net, fs = row["filter_control"], obs["default_network"], obs["default_filesystem"]
        if (policy.get("cleanup_verified") is not True or policy.get("session_closed") is not True
                or set(policy["filters"]) != {"ipv4", "ipv6"}):
            errors.append("dual-family policy cleanup")
        from .dev_windows_control_filter import check_default_filter_evidence
        errors.extend(check_default_filter_evidence(row))
        from .dev_windows_default_net import verify_network_evidence
        errors.extend(verify_network_evidence(net, pid=row["usage"]["worker_pid"],
                                              start_ns=obs["resume_utc_ns"], end_ns=obs["reaped_utc_ns"],
                                              filters=policy["filters"]))
        from .dev_windows_default_fs import assess_filesystem
        fs_check = assess_filesystem(fs, module_sha256=policy["target"]["child_sha256"],
                                     worker_pid=row["usage"]["worker_pid"])
        if fs_check["status"] != fs.get("status") or fs_check["cells"] != fs.get("cells"):
            errors.append("filesystem observations disagree with verdicts")
        if fs.get("cleanup_completed") is not True or fs.get("profile_roots_removed") is not True:
            errors.append("filesystem fixture cleanup")
        result["network"], result["filesystem"] = net["overall_status"], fs_check["status"]
        dimensions = ("mathematical", "numerical", "physical", "empirical")
        if result["network"] != "PASS" or result["filesystem"] != "PASS":
            expected = "FAIL" if "FAIL" in (result["network"], result["filesystem"]) else "HOLD"
            if (row["output"] is not None or row["worker_request_sha256"] is not None
                    or row["status"] != "UNAVAILABLE" or row["code"] != "DEFAULT_PROFILE_GATES_INCOMPLETE"
                    or row["profile_status"] != expected or row["checks"] != dict.fromkeys(dimensions, "NOT_RUN")):
                errors.append("held result differs from the observed control disposition")
        else:
            measured = obs["candidate_math"]
            expected_checks = dict.fromkeys(dimensions, "NOT_APPLICABLE")
            expected_checks["mathematical"] = measured["status"]
            if (row["output"] != measured["output"] or row["worker_request_sha256"] != measured["worker_request_sha256"]
                    or row["profile_status"] != "PASS" or row["code"] != measured["code"]
                    or row["status"] != ("ERROR" if measured["code"] else "SUCCESS") or row["checks"] != expected_checks):
                errors.append("external result disagrees with measured arithmetic and policy")
        if not errors:
            result["status"] = "RECORDED"
    except (KeyError, IndexError, ValueError, AttributeError, TypeError, OverflowError):
        errors.append("missing or invalid native observation")
    return result
