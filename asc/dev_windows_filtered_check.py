"""Verify deliberately filtered worker flow evidence without opening a native handle."""
from .dev_windows_audit_check import _restoration
from .dev_windows_calibration_check import _FLOWS, _digest, _integer, _provider, check_network_arithmetic


# Frozen R28 source bytes from the reviewed Git tree. Windows checkouts
# may convert LF to CRLF, so both complete-file SHA-256 values are pinned.
_REVIEWED_SOURCE_HASHES = {
    "child_sha256": {"af39fec816bccb0520d2f53eb49d86f9ba6dadbedf446f43d996aa1bfae1f3bf",
                     "6b02adc6442c576fb34f5cb8156fde63512e9c5995433b6b87f466c62f240c1f"},
    "backend_sha256": {"22eb3da5965f81af4561a8ea988bd0040c1d0faeef004089213cbb699cde2cd2",
                       "c4f0ea1f4f7dc49630ec157ce9fc2d2ea3680c61dc77961db42e01df2707c163"},
}


def _flow(worker, name, errors):
    obs = worker["observations"]
    probe, controls = obs["network_probe"], obs["child_controls"]
    policy = worker["filter_control"]
    rule = policy["filters"][name]
    raw = obs["filtered_flows"][name]
    result = {"verdict": "HOLD", "security_5157": "NOT_QUERIED", "wfp": "NOT_QUERIED"}
    udp = controls["udp_probe"]
    if name == "tcp":
        src, phase = controls.get("tcp_source_port"), controls.get("tcp_phase")
        outcome, error = controls.get("network_outcome"), controls.get("network_winerror")
        seen, before, after = obs.get("restricted_loopback_accepted"), obs.get("positive_before"), obs.get("positive_after")
        attempted = ((outcome == "WAIT_EXPIRED" and error is None and phase == "WAIT")
                     or (outcome == "WINSOCK_ERROR" and phase == "CONNECT" and _integer(error, 1, 65535)))
    else:
        src, phase = udp.get("source_port"), udp.get("socket_phase")
        outcome, error = udp.get("outcome"), udp.get("winerror")
        seen, before, after = probe.get("udp_received"), probe.get("udp_positive_before"), probe.get("udp_positive_after")
        attempted = (phase == "SEND" and ((outcome == "SENT" and error is None and _integer(udp.get("sent_bytes"), 9, 9))
                     or (outcome == "WINSOCK_ERROR" and _integer(error, 1, 65535) and _integer(udp.get("sent_bytes"), 0, 0))))
    dst = probe.get(name + "_destination_port")
    filter_id = rule.get("filter_id")
    result["filter_id"] = filter_id
    query = raw["query"]
    expected = {"pid": worker["usage"]["worker_pid"], "protocol": 6 if name == "tcp" else 17,
                "dest_port": dst, "source_port": src, "start_utc_ns": obs["resume_utc_ns"],
                "end_utc_ns": obs["reaped_utc_ns"], "filter_id": filter_id}
    if (not _integer(src, 1, 65535) or not _integer(dst, 1, 65535) or not _integer(filter_id, 1, 2**64-1)
            or rule.get("readback_verified") is not True or rule.get("removal_verified") is not True
            or not _integer(policy["target"].get(name + "_dest_port"), dst, dst)
            or type(query) is not dict or set(query) != set(expected)
            or any(type(query[k]) is not int or query[k] != v for k, v in expected.items())):
        errors.append(name + " endpoint, interval, PID or installed filter ID")
        return result
    if seen is True or (name == "tcp" and outcome == "CONNECTED"):
        errors.append(name + " delivery under the explicit test filter")
        result["verdict"] = "CONFIRMED_DELIVERY"
        return result
    if (seen is not False or before is not True or after is not True or not attempted
            or obs.get("loopback_policy", {}).get("status") != "NOT_EXEMPT"):
        errors.append(name + " endpoint controls or missing measurement")
        return result
    telemetry = raw["telemetry"]
    if type(telemetry) is not dict or telemetry.get("read_only") is not True:
        errors.append(name + " missing bounded filter query")
        return result
    for provider in ("security_5157", "wfp"):
        status = result[provider] = _provider(provider, telemetry.get(provider), filter_id)
        if status == "INVALID":
            errors.append(name + " inconsistent " + provider + " filter evidence")
    if result["security_5157"] == "MATCHED":
        result["verdict"] = "FILTER_ID_5157_VERIFIED"
    return result


def assess_filtered_trial(record):
    """Recompute the fixed addition, verify the OS controls and compare two independent filter IDs.

    A positive verdict covers only this staged process under these temporary rules.
    A measured flow with no attributable 5157 remains on hold.
    """
    errors = []
    result = {"status": "INVALID", "errors": errors, "flows": {}, "restoration": None,
              "general_network_enforcement": "HOLD"}
    if (type(record) is not dict or record.get("scope") != "FIXED_FILTERED_ARITHMETIC_TRIAL"
            or record.get("requested") is not True or record.get("acceptance_changed") is not False):
        errors.append("filtered trial scope or selection")
        return result
    if record.get("manager_error") is not None:
        errors.append("audit capture manager failure")
    sensor, worker, window = (record.get(k) for k in ("sensor", "arithmetic_worker", "window_utc_ns"))
    if record.get("code") == "FILTER_HOST_UNAVAILABLE" and all(v is None for v in (sensor, worker, window)) and not errors:
        result["status"] = "UNAVAILABLE"
        return result
    if record.get("code") is not None or type(sensor) is not dict or sensor.get("status") != "RESTORED" or type(worker) is not dict:
        errors.append("missing filtered worker or restored audit interval")
        return result
    result["restoration"] = _restoration(sensor, errors)
    try:
        errors.extend(check_network_arithmetic(worker, expected_scope="WINDOWS_FILTERED_ARITHMETIC_TRIAL"))
        obs, policy, identity = worker["observations"], worker["filter_control"], worker["identity"]
        if worker.get("filter_experiment") != "FIXED_FILTERED_ARITHMETIC" or worker.get("status") != "SUCCESS":
            errors.append("filtered worker did not return the fixed addition")
        if (type(window) is not list or len(window) != 2
                or not all(_integer(t, 1, 2**63-1) for t in (*window, obs["resume_utc_ns"], obs["reaped_utc_ns"]))
                or not window[0] <= obs["resume_utc_ns"] <= obs["reaped_utc_ns"] <= window[1]
                or obs["reaped_utc_ns"] - obs["resume_utc_ns"] > 30_000_000_000):
            errors.append("filtered arithmetic process outside audit window")
        if (policy.get("status") != "REMOVED" or policy.get("session_closed") is not True
                or policy.get("cleanup_verified") is not True or set(policy["filters"]) != set(_FLOWS)
                or set(obs["filtered_flows"]) != set(_FLOWS)):
            errors.append("temporary worker filter installation or cleanup")
        target = policy["target"]
        if target.get("mode") != "STAGED_NETWORK_ARITHMETIC" or any(
                not _digest(target.get(k)) or target[k] != identity.get(k)
                for k in ("program_sha256", "stage_manifest_sha256", "child_sha256", "backend_sha256")):
            errors.append("filter application and actual arithmetic worker identity")
        if any(identity.get(k) not in pins for k, pins in _REVIEWED_SOURCE_HASHES.items()):
            errors.append("reviewed arithmetic child or backend source")
        if (policy["filters"]["tcp"]["filter_id"] == policy["filters"]["udp"]["filter_id"]
                or obs["child_controls"].get("marker_read_winerror") != 5 or obs["child_controls"].get("source_write_winerror") != 5
                or worker.get("filesystem") != "STAGED_SOURCE_WRITE_AND_PRIVATE_MARKER_READ_DENIED"):
            errors.append("distinct filter IDs or staged worker file controls")
        for name in _FLOWS:
            result["flows"][name] = _flow(worker, name, errors)
    except (KeyError, IndexError, AttributeError, TypeError):
        errors.append("incomplete filtered worker receipt")
    if not errors:
        result["status"] = ("VERIFIED_FILTERED_WORKER" if all(f["verdict"] == "FILTER_ID_5157_VERIFIED"
                             for f in result["flows"].values()) else "HOLD")
    return result
