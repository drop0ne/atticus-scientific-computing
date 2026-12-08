"""Independently verify one disposable Windows failure-audit interval."""
from .dev_windows_calibration_check import _FLOWS, _integer, _unforced, assess_calibration, check_network_arithmetic


_SUBCATEGORY = "0cce9226-69ae-11d9-bed3-505054503030"  # Filtering Platform Connection
_ORIGINS = ("APPCONTAINER_LOOPBACK", "OTHER_DOCUMENTED_BLOCK", "UNATTRIBUTED")


def _flags(value):
    return _integer(value, 0, 4)


def _restored_values(sensor):
    before, after = sensor.get("baseline_flags"), sensor.get("restored_flags")
    effective_before, effective_after = sensor.get("baseline_effective_flags"), sensor.get("restored_effective_flags")
    raw_known = _flags(before) and _flags(after)
    effective_known = _flags(effective_before) and _flags(effective_after)
    return {"raw_system_flags_equal": before == after if raw_known else None,
            "system_audit_bits_restored": (before & 3) == (after & 3) if raw_known else None,
            "broker_effective_audit_bits_restored": (effective_before & 3) == (effective_after & 3) if effective_known else None}


def _restoration(sensor, errors):
    before, requested, active, rollback = (sensor.get(k) for k in (
        "baseline_flags", "requested_flags", "active_flags", "rollback_flags"))
    effective_before, effective_active = sensor.get("baseline_effective_flags"), sensor.get("active_effective_flags")
    row = _restored_values(sensor)
    raw_equal, system_equal, effective_equal = (row[k] for k in (
        "raw_system_flags_equal", "system_audit_bits_restored", "broker_effective_audit_bits_restored"))
    if None in row.values() or not all(_flags(v) for v in (requested, active, effective_active)):
        errors.append("missing or invalid subcategory flags")
        return row
    changed = before not in (2, 3)
    if (sensor.get("subcategory") != _SUBCATEGORY or sensor.get("code") is not None
            or sensor.get("native_error") is not None or requested != ((before & 1) | 2)
            or active != requested or not (effective_active & 2)
            or (effective_active & 1) != (effective_before & 1)
            or sensor.get("write_attempted") is not changed or sensor.get("change_applied") is not changed
            or not system_equal or not effective_equal or sensor.get("cleanup_verified") is not True
            or sensor.get("raw_restored") is not raw_equal or sensor.get("effective_restored") is not True):
        errors.append("failure-audit acquisition or restoration")
    closing = sensor.get("pre_rollback_flags")
    if changed and (not _flags(closing) or closing != active):
        errors.append("failure-audit policy changed during the capture interval")
    if (changed and (not _flags(rollback) or rollback != (before or 4))) or (not changed and rollback is not None):
        errors.append("single-subcategory rollback setting")
    windows = sensor.get("privilege_windows")
    settings = [requested, rollback] if changed else []
    if type(windows) is not list or len(windows) != len(settings):
        errors.append("single-setter privilege windows")
    else:
        required = ("original_thread_token_absent", "enabled_verified", "setter_called",
                    "thread_token_restored", "thread_finished")
        for window, flags in zip(windows, settings):
            if (type(window) is not dict or not _flags(window.get("requested_flags"))
                    or window["requested_flags"] != flags or any(window.get(k) is not True for k in required)):
                errors.append("setter thread privilege restoration")
                break
    return row


def _event(row):
    """Validate the bounded 5157 projection produced by the read-only query."""
    if type(row) is not dict or set(row) != {"status", "origin_class", "native_error", "event_id", "policy_modified"}:
        return "INVALID"
    if type(row["event_id"]) is not int or row["event_id"] != 5157 or row["policy_modified"] is not False:
        return "INVALID"
    if row["status"] == "MATCHED" and row["origin_class"] in _ORIGINS and row["native_error"] is None:
        return "MATCHED"
    if row["status"] in ("UNAVAILABLE", "NOT_OBSERVED") and row["origin_class"] is None:
        error = row["native_error"]
        if error is None or row["status"] == "UNAVAILABLE" and _integer(error, 1, 2**32 - 1):
            return row["status"]
    return "INVALID"


def _flow(worker, control_assessment, name, errors):
    obs = worker["observations"]
    controls, network = obs["child_controls"], obs["network_probe"]
    raw = obs["audit_flows"][name]
    worker_verdict = _unforced(worker, name)
    assessment = {"control_provider": control_assessment["providers"]["security_5157"],
                  "control_known_block_verified": control_assessment["known_block_verified"],
                  "unforced_native": worker_verdict, "audit_event": "NO_QUERY",
                  "filter_origin": None, "verdict": worker_verdict}
    if name == "tcp":
        source = controls.get("tcp_source_port")
        outcome, phase, error = controls.get("network_outcome"), controls.get("tcp_phase"), controls.get("network_winerror")
        observed = obs.get("restricted_loopback_accepted")
        positives = (obs.get("positive_before"), obs.get("positive_after"))
        eligible = ((outcome == "WAIT_EXPIRED" and error is None and phase == "WAIT")
                    or (outcome == "WINSOCK_ERROR" and phase == "CONNECT" and type(error) is int and error in (10013, 10060)))
    else:
        udp = controls["udp_probe"]
        source = udp.get("source_port")
        observed = network.get("udp_received")
        positives = (network.get("udp_positive_before"), network.get("udp_positive_after"))
        eligible = (udp.get("socket_phase") == "SEND" and (
            (udp.get("outcome") == "SENT" and udp.get("winerror") is None and _integer(udp.get("sent_bytes"), 9, 9))
            or (udp.get("outcome") == "WINSOCK_ERROR" and type(udp.get("winerror")) is int
                and udp["winerror"] in (10013, 10060))))
    dest = network.get(name + "_destination_port")
    query, event = raw["query"], raw["event"]
    can_query = (eligible and observed is False and all(v is True for v in positives)
                 and _integer(source, 1, 65535) and _integer(dest, 1, 65535)
                 and obs.get("loopback_policy", {}).get("status") == "NOT_EXEMPT"
                 and worker_verdict not in ("UNVERIFIED_CONTROL", "NOT_RUN", "CONFIRMED_DELIVERY"))
    if event is None:
        if can_query:
            errors.append(name + " missing scoped failure query")
        return assessment
    expected = {"pid": worker["usage"]["worker_pid"], "protocol": 6 if name == "tcp" else 17,
                "source_port": source, "dest_port": dest, "start_utc_ns": obs["resume_utc_ns"],
                "end_utc_ns": obs["reaped_utc_ns"]}
    if (not can_query or type(query) is not dict or set(query) != set(expected)
            or not all(type(query[key]) is int and query[key] == value for key, value in expected.items())):
        errors.append(name + " audit query process, protocol, endpoint or window")
        assessment.update(audit_event="INVALID")
        return assessment
    status = assessment["audit_event"] = _event(event)
    if status == "INVALID":
        errors.append(name + " malformed 5157 receipt")
    elif status == "MATCHED":
        origin = assessment["filter_origin"] = event["origin_class"]
        assessment["verdict"] = ("SECURITY_5157_APPCONTAINER_LOOPBACK_BLOCK" if origin == "APPCONTAINER_LOOPBACK"
                                 else "SECURITY_5157_FLOW_BLOCK")
    return assessment


def assess_audit_capture(record):
    """Compare raw policy, positive-control, restricted-worker and per-protocol observations.

    A completed interval can contain an unresolved native flow. Only the worker's
    own matched 5157 or native flow observation can establish a scoped worker verdict.
    """
    errors = []
    result = {"status": "NOT_REQUESTED", "restoration": None, "flows": {}, "errors": errors,
              "general_network_enforcement": "HOLD"}
    if type(record) is not dict:
        return result | {"status": "INVALID", "errors": ["missing audit capture receipt"]}
    sensor, cal, worker, window = (record.get(k) for k in ("sensor", "calibration", "arithmetic_worker", "window_utc_ns"))
    if (record.get("scope") != "HOSTED_FILTERING_FAILURE_AUDIT" or type(record.get("requested")) is not bool
            or record.get("acceptance_changed") is not False):
        errors.append("audit capture scope or selection")
    if record.get("manager_error") is not None:
        errors.append("audit capture manager error")
    if record.get("requested") is not True:
        if any(v is not None for v in (sensor, cal, worker, window, record.get("calibration_assessment"))):
            errors.append("unselected audit capture contains observations")
    elif type(sensor) is not dict or sensor.get("status") not in ("RESTORED", "UNAVAILABLE"):
        errors.append("failure-audit capture final setting status")
    elif sensor["status"] == "UNAVAILABLE":
        result["status"] = "UNAVAILABLE"
        if sensor.get("write_attempted") is True:
            result["restoration"] = _restored_values(sensor)
        if (any(v is not None for v in (cal, worker, window, record.get("calibration_assessment")))
                or not sensor.get("code") or sensor.get("write_attempted") is True):
            errors.append("unavailable failure-audit capture")
    else:
        result["restoration"] = _restoration(sensor, errors)
        try:
            errors.extend(check_network_arithmetic(worker))
            derived = assess_calibration(cal, worker)
            if record.get("calibration_assessment") != derived or derived["errors"] or derived["status"] not in ("HOLD", "VERIFIED_CONTROL_TELEMETRY"):
                errors.append("independent known-block control assessment")
            phases = cal["phases"]
            times = [window[0]]
            for phase in ("baseline", "blocked", "restored"):
                times.extend((phases[phase]["start_utc_ns"], phases[phase]["end_utc_ns"]))
            obs = worker["observations"]
            times.extend((obs["resume_utc_ns"], obs["reaped_utc_ns"], window[1]))
            if (type(window) is not list or len(window) != 2 or not all(_integer(t, 1, 2**63-1) for t in times)
                    or times != sorted(times) or obs["reaped_utc_ns"] - obs["resume_utc_ns"] > 30_000_000_000):
                errors.append("fresh controls and worker outside audit capture window")
            for name in _FLOWS:
                flow = _flow(worker, derived["flows"][name], name, errors)
                result["flows"][name] = flow
                if flow["unforced_native"] in ("NOT_RUN", "UNVERIFIED_CONTROL"):
                    errors.append(name + " unverified arithmetic worker controls")
            if record.get("worker_errors") != []:
                errors.append("audited worker failed its evidence gate")
            result["status"] = "RECORDED"
        except (KeyError, IndexError, AttributeError, TypeError):
            errors.append("missing known-block or arithmetic worker measurements")
    if errors:
        result["status"] = "INVALID"
    return result
