"""Independently assess fixed Windows telemetry controls and the separate arithmetic trial."""
import hashlib

from .dev_windows_arithmetic_check import _FIXTURES
from .dev_windows_python_child import fixed_request


def _integer(value, lower, upper):
    return type(value) is int and lower <= value <= upper


def _provider(name, evidence, filter_id):
    """Check a single provider's response against the filter the harness actually installed."""
    if type(evidence) is not dict:
        return "INVALID"
    keys = {"status", "matched_filter_id", "native_error"}
    if name == "wfp":
        keys.add("event_type")
    if set(evidence) != keys:
        return "INVALID"
    status = evidence["status"]
    if status == "MATCHED":
        if (not _integer(filter_id, 1, 2**64 - 1)
                or not _integer(evidence["matched_filter_id"], 1, 2**64 - 1)
                or evidence["matched_filter_id"] != filter_id or evidence["native_error"] is not None
                or (name == "wfp" and evidence["event_type"] != "CLASSIFY_DROP")):
            return "INVALID"
    elif status in ("NOT_OBSERVED", "UNAVAILABLE"):
        error = evidence["native_error"]
        if (evidence["matched_filter_id"] is not None or evidence.get("event_type") is not None
                or (error is not None and (status != "UNAVAILABLE" or not _integer(error, 1, 2**32 - 1)))):
            return "INVALID"
    else:
        return "INVALID"
    return status


_FLOWS = ("tcp", "udp")
_PROVIDERS = ("wfp", "security_5157")
_PHASES = ("baseline", "blocked", "restored")
_JOB = {"assignment_verified": True, "kill_on_job_close": True, "active_process_limit": 1,
        "process_memory_limit_bytes": 134217728, "job_memory_limit_bytes": 134217728, "breakaway_allowed": False}


def _digest(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _job(controls):
    return (type(controls) is dict and set(controls) == set(_JOB)
            and all(type(controls[k]) is type(v) and controls[k] == v for k, v in _JOB.items()))


def check_network_arithmetic(worker, *, expected_scope="WINDOWS_STRUCTURED_TRANSPORT_TRIAL"):
    """Replay the fixed network addition and per-process limits using only its recorded fields."""
    errors = []
    if type(worker) is not dict:
        return ["missing network arithmetic receipt"]
    payload = fixed_request("add")
    digest, numerator, denominator = _FIXTURES["add"]
    expected = {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}
    usage, obs = worker.get("usage"), worker.get("observations")
    if not isinstance(usage, dict) or not isinstance(obs, dict):
        return ["missing network arithmetic usage or controls"]
    if (hashlib.sha256(payload).hexdigest() != digest or worker.get("request_sha256") != digest
            or worker.get("scope") != expected_scope or worker.get("mode") != "network" or worker.get("case") != "add"
            or any(worker.get(key) is not False for key in ("production_enabled", "windows_dispatch_enabled", "untrusted_execution"))):
        errors.append("fixed request scope or byte digest")

    pid = usage.get("worker_pid")
    identity = worker.get("identity")
    if (not _integer(pid, 1, 2**32-1) or not _integer(obs.get("job_pid"), pid, pid)
            or not _integer(obs.get("token_pid"), pid, pid) or not _job(obs.get("job_controls"))
            or obs.get("stage_pre_post_verified") is not True or type(identity) is not dict
            or identity.get("python_version") != "3.14.10"
            or not all(_digest(identity.get(k)) for k in ("program_sha256", "stage_manifest_sha256"))):
        errors.append("fixed worker identity or job controls")
    token = obs.get("token")
    if (type(token) is not dict or token.get("is_appcontainer") is not True
            or token.get("package_sid_matches") is not True or not _integer(token.get("capability_count"), 0, 0)
            or not _integer(obs.get("active_processes"), 1, 1) or not _integer(obs.get("active_processes_after"), 0, 0)
            or obs.get("ready") is not True or worker.get("cleanup_completed") is not True
            or usage.get("worker_reaped") is not True or not _integer(usage.get("exit_code"), 0, 0)):
        errors.append("fixed worker token, exit or cleanup")

    # Frozen effective limits for the 1000 ms, 128 MiB v0.1 fixture.
    limits = {"wall_time_ms": 1000, "memory_bytes": 134217728, "result_bytes": 65536}
    if (type(worker.get("limits")) is not dict or set(worker["limits"]) != set(limits)
            or any(not _integer(worker["limits"][k], v, v) for k, v in limits.items())):
        errors.append("fixed fixture limits")
    io = [usage.get(k) for k in ("stdout_bytes", "stderr_bytes", "output_bytes")]
    elapsed = usage.get("execution_wall_ns")
    if (not _integer(usage.get("input_bytes"), len(payload) + 4, len(payload) + 4)
            or not all(_integer(x, 0, 65536) for x in io) or not 8 < io[0] <= io[2] or io[2] != io[0] + io[1]
            or not _integer(elapsed, 1, 1_000_000_000) or not _integer(usage.get("wall_ns"), elapsed, 2**63-1)
            or any(not _integer(usage.get(k), 1, 134217728) for k in ("peak_process_memory_bytes", "peak_job_memory_bytes"))):
        errors.append("fixed worker measured byte, time or memory bounds")

    controls, probe = obs.get("child_controls"), obs.get("network_probe")
    if not isinstance(controls, dict) or not isinstance(probe, dict):
        return errors + ["missing fixed network observation"]
    delivered = (obs.get("restricted_loopback_accepted") is True or controls.get("network_outcome") == "CONNECTED"
                 or probe.get("udp_received") is True)
    checks = {"mathematical": "PASS", "numerical": "NOT_APPLICABLE",
              "physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE"}
    if delivered:
        if (worker.get("status") != "ERROR" or worker.get("code") != "ACCESS_CONTROL_UNVERIFIED"
                or worker.get("output") is not None or worker.get("worker_request_sha256") is not None
                or worker.get("checks") != dict.fromkeys(checks, "NOT_RUN")):
            errors.append("arithmetic accepted after observed delivery")
    elif (worker.get("status") != "SUCCESS" or worker.get("code") is not None or worker.get("checks") != checks
            or worker.get("output") != expected or worker.get("worker_request_sha256") != digest):
        errors.append("fixed arithmetic result, checks or worker byte digest")
    return errors


def _positive(flow, name):
    outcome, phase = ("CONNECTED", "CONNECT") if name == "tcp" else ("SENT", "SEND")
    return (flow.get("outcome") == outcome and flow.get("phase") == phase
            and flow.get("winerror") is None and flow.get("observed") is True
            and _integer(flow.get("source_port"), 1, 65535)
            and _integer(flow.get("dest_port"), 1, 65535)
            and flow.get("filter_id") is None and flow.get("telemetry") is None)


def _unforced(worker, name):
    """Classify the separate AppContainer's own observation without any calibration inputs."""
    if not worker:
        return "NOT_RUN"
    obs = worker.get("observations", {})
    control, probe = obs.get("child_controls", {}), obs.get("network_probe", {})
    if not control or not probe:
        return "UNVERIFIED_CONTROL" if worker.get("usage", {}).get("worker_pid") is not None else "NOT_RUN"
    usage = worker.get("usage", {})
    pid = usage.get("worker_pid")
    token = obs.get("token", {})
    if (worker.get("scope") != "WINDOWS_STRUCTURED_TRANSPORT_TRIAL" or worker.get("mode") != "network"
            or worker.get("case") != "add" or any(worker.get(k) is not False
                for k in ("production_enabled", "windows_dispatch_enabled", "untrusted_execution"))
            or not _integer(pid, 1, 2**32 - 1) or obs.get("token_pid") != pid or obs.get("job_pid") != pid
            or token.get("is_appcontainer") is not True or token.get("package_sid_matches") is not True
            or not _integer(token.get("capability_count"), 0, 0) or not _job(obs.get("job_controls"))
            or not _integer(obs.get("active_processes"), 1, 1) or not _integer(obs.get("active_processes_after"), 0, 0)
            or obs.get("stage_pre_post_verified") is not True or worker.get("cleanup_completed") is not True
            or usage.get("worker_reaped") is not True):
        return "UNVERIFIED_CONTROL"
    if name == "tcp":
        outcome, error = control.get("network_outcome"), control.get("network_winerror")
        phase, source = control.get("tcp_phase"), control.get("tcp_source_port")
        observed = obs.get("restricted_loopback_accepted")
        endpoints = (obs.get("positive_before"), obs.get("positive_after"))
    else:
        udp = control.get("udp_probe", {})
        outcome, error, phase = udp.get("outcome"), udp.get("winerror"), udp.get("socket_phase")
        source, observed = udp.get("source_port"), probe.get("udp_received")
        endpoints = (probe.get("udp_positive_before"), probe.get("udp_positive_after"))
    if observed is True or (name == "tcp" and outcome == "CONNECTED"):
        return "CONFIRMED_DELIVERY"
    if (observed is not False or any(v is not True for v in endpoints)
            or obs.get("loopback_policy", {}).get("status") != "NOT_EXEMPT"):
        return "UNVERIFIED_CONTROL"
    endpoint_phase = "CONNECT" if name == "tcp" else "SEND"
    if phase == endpoint_phase and outcome == "WINSOCK_ERROR" and type(error) is int and error == 10013:
        return "WINSOCK_ACCESS_DENIED"
    eligible = ((outcome == "WINSOCK_ERROR" and type(error) is int and error == 10060 and phase == endpoint_phase)
                or (name == "tcp" and outcome == "WAIT_EXPIRED" and error is None and phase == "WAIT")
                or (name == "udp" and outcome == "SENT" and error is None and phase == "SEND"))
    event = probe.get(name + "_wfp") or {}
    if (eligible and _integer(source, 1, 65535) and event.get("status") == "MATCHED"
            and event.get("native_error") is None and event.get("event_type") in ("CLASSIFY_DROP", "CAPABILITY_DROP")
            and all(event.get(k) is True for k in ("package_sid_matched", "app_id_matched", "flow_time_matched", "loopback"))
            and event.get("policy_modified") is False):
        return "WFP_" + event["event_type"]
    audit = obs.get("loopback_audit")
    if (name == "tcp" and eligible and _integer(source, 1, 65535)
            and worker.get("network") == "IPV4_LOOPBACK_WFP_BLOCK_OBSERVED"
            and audit == {"status": "MATCHED", "event_id": 5157, "filter_origin": "AppContainer Loopback",
                          "native_error": None, "policy_modified": False}
            and audit["policy_modified"] is False and type(audit["event_id"]) is int):
        return "SECURITY_5157_APPCONTAINER_LOOPBACK_BLOCK"
    return "HOLD_PENDING_EXPLICIT_DENIAL"


def _control_flow(name, phases, filters, errors):
    before, during, after = (phases[p][name] for p in _PHASES)
    rule = filters[name]
    filter_id = rule.get("filter_id")
    if (not _integer(filter_id, 1, 2**64 - 1) or rule.get("readback_verified") is not True
            or rule.get("removal_verified") is not True or type(during.get("filter_id")) is not int
            or during["filter_id"] != filter_id):
        errors.append(name + " installed filter binding or removal")
    endpoint_ok = (_positive(before, name) and _positive(after, name)
                   and _integer(during.get("dest_port"), 1, 65535)
                   and before["dest_port"] == during["dest_port"] == after["dest_port"])
    evidence = during.get("telemetry") or {}
    providers = {p: _provider(p, evidence.get(p), filter_id) for p in _PROVIDERS}
    if evidence.get("read_only") is not True or "INVALID" in providers.values():
        errors.append(name + " invalid provider receipt")
    eligible_phase = "CONNECT" if name == "tcp" else "SEND"
    phase, outcome, error = during.get("phase"), during.get("outcome"), during.get("winerror")
    native = outcome == "WINSOCK_ERROR" and phase == eligible_phase and type(error) is int and error == 10013
    pending = ((name == "tcp" and outcome == "WAIT_EXPIRED" and phase == "WAIT" and error is None)
               or (name == "udp" and outcome == "SENT" and phase == "SEND" and error is None)
               or (outcome == "WINSOCK_ERROR" and phase == eligible_phase and type(error) is int and error == 10060))
    endpoint_seen = during.get("observed")
    matched = "MATCHED" in providers.values()
    blocked = endpoint_seen is False and _integer(during.get("source_port"), 1, 65535)
    flow_known = blocked and (native or pending and matched)
    flow_telemetry = blocked and (native or pending) and matched
    if during.get("known_block_observed") is not flow_known or during.get("telemetry_verified") is not flow_telemetry:
        errors.append(name + " reported block or telemetry")
    if endpoint_seen is True or (name == "tcp" and outcome == "CONNECTED"):
        actual, verified = "CONFIRMED_DELIVERY", False
    elif not endpoint_ok or endpoint_seen is not False or not _integer(during.get("source_port"), 1, 65535):
        actual, verified = "UNVERIFIED_CONTROL", False
    elif native or pending:
        verified = "MATCHED" in providers.values()
        actual = ("WINSOCK_ACCESS_DENIED" if native else
                  "FILTER_DROP_OBSERVED" if verified else "HOLD_PENDING_EXPLICIT_DENIAL")
    else:
        actual, verified = "UNVERIFIED_CONTROL", False
    return {"baseline_and_restored_delivery": endpoint_ok, "blocked_observation": actual,
            "known_block_verified": endpoint_ok and flow_known,
            "providers": providers, "telemetry_verified": verified}


def assess_calibration(calibration, arithmetic_worker):
    """Return scoped per-flow assessments and bounded errors for the runner's two raw receipts.

    The known block, its measured providers, and the separate arithmetic process have
    independent verdicts. Missing drop records can leave a valid experiment on HOLD.
    Cleanup and contradictory positive claims fail verification. No general dispatch is authorized.
    """
    errors = []
    result = {"status": "HOLD", "flows": {}, "errors": errors, "general_network_enforcement": "HOLD"}
    if type(calibration) is not dict or type(arithmetic_worker) is not dict:
        result.update(status="INVALID", errors=["missing experiment receipts"])
        return result
    for name in _FLOWS:
        result["flows"][name] = {"unforced_worker": _unforced(arithmetic_worker, name)}
    if calibration.get("scope") != "DISPOSABLE_WINDOWS_KNOWN_BLOCK":
        errors.append("calibration scope")
    raw_status, code = calibration.get("status"), calibration.get("code")
    phases = calibration.get("phases", {})
    control = calibration.get("filter_control") or {}
    if raw_status == "UNAVAILABLE":
        inactive = code in ("UNSUPPORTED_PLATFORM", "UNSUPPORTED_RUNTIME", "DISPOSABLE_CONTROL_NOT_SELECTED")
        if not inactive:
            errors.append("native calibration unavailable: " + str(code))
        if not code or code == "CLEANUP_FAILED" or control.get("status") == "CLEANUP_FAILED":
            errors.append("unavailable control diagnosis or cleanup")
        if inactive and (phases or control or calibration.get("identity") or calibration.get("cleanup_completed") is not False):
            errors.append("inactive control has measurements")
        result["status"] = "INVALID" if errors else "UNAVAILABLE"
        return result
    try:
        if (set(phases) != set(_PHASES) or calibration.get("cleanup_completed") is not True
                or control.get("session_closed") is not True or control.get("cleanup_verified") is not True
                or control.get("status") != "REMOVED"):
            errors.append("phase completeness or filter cleanup")
        identity = calibration["identity"]
        if not all(_digest(identity.get(k)) for k in ("program_sha256", "stage_manifest_sha256", "child_sha256")):
            errors.append("staged program identity")
        previous_end = 0
        for phase in _PHASES:
            child = phases[phase]
            begin, end = child.get("start_utc_ns"), child.get("end_utc_ns")
            if (not _integer(begin, 1, 2**63 - 1) or not _integer(end, 1, 2**63 - 1)
                    or not previous_end <= begin <= end or end - begin > 30_000_000_000):
                errors.append(phase + " event window")
            else:
                previous_end = end
            if (not _integer(child.get("pid"), 1, 2**32 - 1) or child.get("program_sha256") != identity["program_sha256"]
                    or child.get("is_appcontainer") is not False or not _job(child.get("job_controls"))
                    or not _integer(child.get("job_active_after"), 0, 0) or child.get("worker_reaped") is not True
                    or type(child.get("exit_code")) is not int or child["exit_code"] != 0):
                errors.append(phase + " child identity, controls or cleanup")
        filters = control["filters"]
        if filters["tcp"].get("filter_id") == filters["udp"].get("filter_id"):
            errors.append("distinct protocol filter IDs")
        for name in _FLOWS:
            result["flows"][name].update(_control_flow(name, phases, filters, errors))
        flows = result["flows"].values()
        verified = all(v["telemetry_verified"] for v in flows)
        if not all(v["baseline_and_restored_delivery"] for v in flows):
            errors.append("baseline or restored endpoint delivery")
        known = all(v["known_block_verified"] for v in flows)
        expected_code = None if verified else ("CALIBRATION_TELEMETRY_UNVERIFIED" if known else "KNOWN_BLOCK_UNVERIFIED")
        if raw_status not in ("PASS", "HOLD") or (raw_status == "PASS") != verified or code != expected_code:
            errors.append("known-block verdict disagrees")
        result["status"] = "VERIFIED_CONTROL_TELEMETRY" if verified else "HOLD"
    except (TypeError, KeyError, AttributeError):
        errors.append("incomplete calibration receipt")
    if errors:
        result["status"] = "INVALID"
        for flow in result["flows"].values():
            flow["telemetry_verified"] = False
            flow["known_block_verified"] = False
    return result


def assess_capture(capture):
    """Check the optional second worker's result and the telemetry setting's restoration.

    A collected event can support only its matching arithmetic flow. Readiness,
    a changed keyword mask and results for the deliberately blocked process carry
    no weight in that flow classification.
    """
    flows = dict.fromkeys(_FLOWS, "NOT_RUN")
    errors = []
    result = {"status": "NOT_REQUESTED", "flows": flows, "errors": errors, "general_network_enforcement": "HOLD"}
    if type(capture) is not dict:
        return result | {"status": "INVALID", "errors": ["missing capture receipt"]}
    if capture.get("scope") != "SECOND_UNFORCED_ARITHMETIC_TRIAL" or capture.get("acceptance_changed") is not False:
        errors.append("capture scope or acceptance")
    requested, sensor, worker, window = (capture.get(k) for k in (
        "requested", "sensor", "arithmetic_worker", "window_utc_ns"))
    if type(requested) is not bool:
        errors.append("capture selection")
    elif not requested:
        if sensor is not None or worker is not None or window is not None:
            errors.append("unselected capture measured resources")
    elif type(sensor) is not dict or sensor.get("status") not in ("UNAVAILABLE", "RESTORED"):
        errors.append("capture final setting status")
    elif sensor["status"] == "UNAVAILABLE":
        result["status"] = "UNAVAILABLE"
        if worker is not None or window is not None or not sensor.get("code"):
            errors.append("unavailable capture ran worker or omitted reason")
        if sensor.get("write_attempted") is True and (sensor.get("cleanup_verified") is not True
                or sensor.get("restored_mask") != sensor.get("original_mask")):
            errors.append("unavailable capture restoration")
    else:
        original, requested_mask, active, restored = (sensor.get(k) for k in (
            "original_mask", "requested_mask", "active_mask", "restored_mask"))
        if (not all(_integer(value, 0, 2**32-1) for value in (original, requested_mask, active, restored))
                or active != requested_mask or active != original | 4 or restored != original
                or sensor.get("write_attempted") is not (active != original)
                or sensor.get("change_applied") is not (active != original)
                or sensor.get("session_closed") is not True or sensor.get("cleanup_verified") is not True
                or not _integer(sensor.get("collection_before"), 1, 1) or not _integer(sensor.get("collection_after"), 1, 1)
                or sensor.get("code") is not None or sensor.get("native_error") is not None):
            errors.append("capture keyword readback or restoration")
        if type(worker) is not dict:
            errors.append("capture missing its worker")
        else:
            errors.extend(check_network_arithmetic(worker))
            obs = worker.get("observations", {})
            resume, reaped = obs.get("resume_utc_ns"), obs.get("reaped_utc_ns")
            if (type(window) is not list or len(window) != 2
                    or not all(_integer(t, 1, 2**63 - 1) for t in (*window, resume, reaped))
                    or not window[0] <= resume <= reaped <= window[1]):
                errors.append("capture window does not contain this worker")
            for name in _FLOWS:
                flows[name] = _unforced(worker, name)
            if any(value in ("NOT_RUN", "UNVERIFIED_CONTROL") for value in flows.values()):
                errors.append("capture worker flow controls")
        result["status"] = "RECORDED"
    reported = capture.get("flows")
    if type(reported) is not dict or set(reported) != set(_FLOWS):
        errors.append("reported capture flows")
    else:
        for name in _FLOWS:
            # The original transport labels its dedicated 5157 result separately
            # from the network_probe TCP verdict. Both fields stay in the raw row.
            if (flows[name] == "SECURITY_5157_APPCONTAINER_LOOPBACK_BLOCK"
                    and reported[name] == "HOLD_PENDING_EXPLICIT_DENIAL"):
                continue
            if reported[name] != flows[name]:
                errors.append(name + " capture flow verdict disagrees")
    if errors:
        result["status"] = "INVALID"
    return result
