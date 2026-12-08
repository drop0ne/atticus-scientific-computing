"""Opt-in Windows developer candidate for the seven reviewed framed scalar fixtures."""
from contextlib import ExitStack, contextmanager
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sys
import time

from . import dev_windows_appcontainer as container
from . import dev_windows_job as jobs
from . import dev_windows_transport as transport
from .contracts import decode_request, fields, require, unique_object
from .dev_windows_staging import stage_python
from .dev_worker import _check_math
from .resources import plan_resources


_WORKLOADS = ("arithmetic", "wait", "flood", "cancel-after-ready", "memory", "output-at-limit", "output-over-limit")
_SCOPE = "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL"


def _case(payload, workload):
    require(type(workload) is str and workload in _WORKLOADS, "Unknown developer workload")
    request = decode_request(payload)
    case = next((name for name in transport.CASES if request == decode_request(transport.transport_request(name))), None)
    require(case is not None, "Request outside reviewed developer fixtures")
    if workload != "arithmetic":
        require(payload == transport.transport_request("add"), "Resource probe requires the canonical fixed request")
    return case, request


def _record(payload, case, workload):
    return {"schema_version": 1, "scope": _SCOPE, "case": case, "mode": workload,
            "status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM", "profile_status": "NOT_RUN",
            "admission": "HOLD", "production_enabled": False, "windows_dispatch_enabled": False,
            "untrusted_execution": False, "limits": plan_resources(payload)["effective_limits"],
            "observations": {"ready": False, "job_termination_requested": False},
            "usage": {"worker_pid": None, "worker_reaped": False, "input_bytes": 0, "output_bytes": 0,
                      "stdout_bytes": 0, "stderr_bytes": 0, "wall_ns": None, "execution_wall_ns": None, "exit_code": None,
                      "setup_wall_ns": None, "evidence_collection_wall_ns": None, "cleanup_wall_ns": None,
                      "guardian_trial_wall_ns": None, "supervisor_replay_wall_ns": None},
            "identity": {}, "filter_control": {}, "cleanup_completed": False, "output": None,
            "request_sha256": hashlib.sha256(payload).hexdigest(), "worker_request_sha256": None,
            "checks": dict.fromkeys(("mathematical", "numerical", "physical", "empirical"), "NOT_RUN")}


def _selected(row, disposable_runner):
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or ctypes.sizeof(ctypes.c_void_p) != 8:
        return False
    if disposable_runner is not True:
        row["code"] = "DEFAULT_PROFILE_NOT_SELECTED"
        return False
    if not container._pinned_runtime():
        row["code"] = "UNSUPPORTED_RUNTIME"
        return False
    from .dev_windows_control_filter import hosted_default_network_allowed
    if not hosted_default_network_allowed():
        row["code"] = "DEFAULT_PROFILE_HOST_UNAVAILABLE"
        return False
    return True


def run_default_profile_trial(payload=None, *, disposable_runner=False, workload="arithmetic", cancel=None):
    """Run a trusted reviewed fixture in the candidate policy through a guardian.

    Payload is the exact bounded UTF-8 request. An omitted payload selects the
    canonical fixed addition. A local cancellation event is optional. The
    returned observation does not admit this candidate for production.
    """
    if payload is None:
        payload = transport.transport_request("add")
    case, _ = _case(payload, workload)
    row = _record(payload, case, workload)
    if not _selected(row, disposable_runner):
        return row
    if cancel is not None and cancel.is_set():
        row.update(status="CANCELLED", code="CANCELLED")
        return row
    from .dev_windows_default_lifecycle import supervise_default_trial
    row = supervise_default_trial(payload, workload, cancel)
    releasing = row.get("profile_status") == "PASS" or row.get("output") is not None
    if releasing or (workload == "arithmetic" and row.get("profile_status") in ("HOLD", "FAIL")):
        # The guardian's terminal record now includes filter removal and reap.
        # Recompute each component before releasing an outcome to this caller.
        from .dev_windows_default_check import assess_worker
        with _timed(row["usage"], "supervisor_replay_wall_ns"):
            verification = assess_worker(row, payload, require_supervisor_replay=False)
        if releasing and (verification["status"] != "RECORDED" or verification["network"] != "PASS"
                          or verification["filesystem"] != "PASS"):
            row.update(status="ERROR", code="DEFAULT_PROFILE_REPLAY_FAILED", profile_status="FAIL",
                       output=None, worker_request_sha256=None)
            row["checks"] = dict.fromkeys(row["checks"], "NOT_RUN")
    return row


@contextmanager
def _required_policy(staged, evidence):
    from .dev_windows_control_filter import ControlFilterError, _default_target_bound, controlled_default_network
    try:
        with controlled_default_network(staged, evidence):
            rules = evidence.get("filters", {})
            require(evidence.get("status") == "ACTIVE" and set(rules) == {"ipv4", "ipv6"}, "Incomplete policy")
            require(_default_target_bound(staged, evidence.get("target", {})), "Policy target is unverified")
            for family, layer in (("ipv4", "ALE_AUTH_CONNECT_V4"), ("ipv6", "ALE_AUTH_CONNECT_V6")):
                rule = rules[family]
                require(type(rule.get("filter_id")) is int and 0 < rule["filter_id"] < 2**64
                        and rule.get("readback_verified") is True and rule.get("action") == "BLOCK"
                        and rule.get("layer") == layer and rule.get("conditions") == ["ALE_APP_ID"],
                        "Unexpected policy readback")
            require(rules["ipv4"]["filter_id"] != rules["ipv6"]["filter_id"], "Non-distinct family rules")
            yield
    except ControlFilterError as exc:
        evidence["error"] = {"operation": exc.operation, "native_error": exc.native_error}
        raise container._Unavailable(exc.operation, exc.native_error) from exc
    if (evidence.get("status") != "REMOVED" or evidence.get("cleanup_verified") is not True
            or evidence.get("session_closed") is not True
            or not all(evidence["filters"][key].get("removal_verified") is True for key in ("ipv4", "ipv6"))):
        raise container._Unavailable("DEFAULT_POLICY_CLEANUP_UNVERIFIED")


def _checked_reply(data, row, request):
    require(data.startswith(b"ASC1") and len(data) >= 8, "Missing candidate terminal frame")
    size = int.from_bytes(data[4:8], "little")
    require(0 < size == len(data) - 8 <= 16384, "Malformed candidate terminal frame")
    reply = json.loads(data[8:].decode("utf-8"), object_pairs_hook=unique_object)
    fields(reply, {"request_sha256", "output", "code", "controls"})
    fields(reply["controls"], {"filesystem", "network"})
    require(reply["request_sha256"] == row["request_sha256"], "Candidate input digest mismatch")
    expected = {"division_zero": "INVALID_OPERATION", "overflow": "OUTPUT_LIMIT_EXCEEDED"}.get(row["case"])
    require(reply["code"] == expected and (not expected or reply["output"] is None), "Unexpected arithmetic outcome")
    math = "NOT_APPLICABLE" if expected else ("PASS" if _check_math(request, reply["output"]) else "FAIL")
    result = {"status": math, "code": expected, "output": reply["output"], "worker_request_sha256": reply["request_sha256"]}
    row["observations"]["candidate_math"] = result
    require(math != "FAIL", "Independent arithmetic mismatch")
    return reply["controls"]


def _host_identity():
    version = sys.getwindowsversion()
    def image_tag(key):
        value = os.environ.get(key, "")
        return value if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", value) else None
    return {"os": "Windows", "edition": platform.win32_edition(), "build": version.build,
            "release": platform.release(), "machine": platform.machine(), "python": platform.python_version(),
            "runner_image": image_tag("ImageOS"), "runner_image_version": image_tag("ImageVersion")}


@contextmanager
def _timed(usage, key):
    """Retain elapsed monotonic time for both normal completion and failed attempts."""
    start = time.monotonic_ns()
    try:
        yield
    finally:
        usage[key] = time.monotonic_ns() - start


def _roots_removed(roots):
    """Only an actual missing-directory result demonstrates root removal."""
    if not roots:
        return False
    for root in roots:
        try:
            root.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return False
        return False
    return True


def _run_guarded_default(payload, workload, guardian):
    """Execute inside the process that owns the dynamic policy and observes Job exit."""
    case, request = _case(payload, workload)
    row = _record(payload, case, workload)
    if not _selected(row, True):
        return row
    from .dev_windows_default_fs import default_filesystem_fixtures
    from .dev_windows_default_lifecycle import Guardian
    from .dev_windows_default_net import default_network_endpoints
    if not isinstance(guardian, Guardian) or not guardian.supervisor_alive():
        row["code"] = "DEFAULT_GUARDIAN_UNVERIFIED"
        return row
    obs, usage = row["observations"], row["usage"]
    started = time.monotonic_ns()
    cleanup_started = fs = None
    try:
        try:
            with ExitStack() as owned:
                try:
                    with _timed(usage, "setup_wall_ns"):
                        row["host"] = _host_identity()
                        api, native = container._WinAPI(), jobs._native()
                        system = ctypes.create_unicode_buffer(32768)
                        if not 0 < api.GetSystemDirectoryW(system, len(system)) < len(system):
                            raise container._Unavailable("SYSTEM_DIRECTORY")
                        endpoints = owned.enter_context(default_network_endpoints())
                        sid, name = owned.enter_context(container._temporary_profile(api))
                        staged = owned.enter_context(stage_python(sid, name, structured=True, network_probe=True,
                                                                   default_profile=True))
                        if staged.identity.get("pre_launch_readback") is not True:
                            raise container._Unavailable("STAGE_PRE_LAUNCH_UNVERIFIED")
                        fs = owned.enter_context(default_filesystem_fixtures(staged, sid, name))
                        obs["default_filesystem"] = fs.evidence
                        env = {"SystemRoot": str(Path(system.value).parent), **endpoints.environment, **fs.environment}
                        owned.enter_context(_required_policy(staged, row["filter_control"]))
                    data, failure = transport._launch(api, native, fs.cwd, staged, sid, name, env,
                                                      payload, guardian, row, guardian=guardian,
                                                      inspect_suspended=fs.check_suspended_canary)
                    if not failure:
                        with _timed(usage, "evidence_collection_wall_ns"):
                            reply = _checked_reply(data, row, request)
                            obs["default_filesystem"] = fs.measure(reply["filesystem"])
                            obs["default_network"] = endpoints.measure(
                                reply["network"], pid=usage["worker_pid"], executable=staged.executable,
                                start_ns=obs["resume_utc_ns"], end_ns=obs["reaped_utc_ns"],
                                filters=row["filter_control"]["filters"])
                finally:
                    cleanup_started = time.monotonic_ns()
        finally:
            # The outer AppContainer deletion has now run, even if another owned
            # resource raised during setup or cleanup. Never publish local roots.
            if fs is not None:
                fs.evidence["profile_roots_removed"] = _roots_removed(fs.profile_roots)
        if fs.evidence.get("profile_roots_removed") is not True:
            raise container._Unavailable("DEFAULT_PROFILE_ROOT_CLEANUP_UNVERIFIED")
        if fs.evidence.get("cleanup_completed") is not True:
            raise container._Unavailable("DEFAULT_FILESYSTEM_CLEANUP_UNVERIFIED")
        if staged.identity.get("post_run_readback") is not True or not _roots_removed((staged.executable.parent,)):
            raise container._Unavailable("DEFAULT_STAGE_CLEANUP_UNVERIFIED")
        obs["stage_pre_post_verified"] = True
        row["cleanup_completed"] = True
        if failure:
            status = {"CANCELLED": "CANCELLED", "OUTPUT_AT_LIMIT_VERIFIED": "DIAGNOSTIC"}.get(failure, "ERROR")
            row.update(status=status, code=failure)
        else:
            fs_status = obs["default_filesystem"].get("status")
            net_status = obs["default_network"].get("overall_status")
            if fs_status != "PASS" or net_status != "PASS":
                verdict = "FAIL" if "FAIL" in (net_status, fs_status) else "HOLD"
                row.update(status="UNAVAILABLE", code="DEFAULT_PROFILE_GATES_INCOMPLETE", profile_status=verdict)
            else:
                math = obs["candidate_math"]
                row["checks"].update(mathematical=math["status"], numerical="NOT_APPLICABLE",
                                     empirical="NOT_APPLICABLE", physical="NOT_APPLICABLE")
                row.update(status="ERROR" if math["code"] else "SUCCESS", code=math["code"], profile_status="PASS",
                           output=math["output"], worker_request_sha256=math["worker_request_sha256"])
    except container._Unavailable as exc:
        row.update(code=exc.step, native_error=exc.error)
    except (OSError, AttributeError) as exc:
        row.update(code="DEFAULT_PROFILE_CONTROL_UNAVAILABLE", native_error=getattr(exc, "winerror", None))
    except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        row.update(status="ERROR", code="INVALID_DEFAULT_PROFILE_EVIDENCE")
    finally:
        ended = time.monotonic_ns()
        if cleanup_started is not None:
            usage["cleanup_wall_ns"] = ended - cleanup_started
        usage["guardian_trial_wall_ns"] = ended - started
    return row
