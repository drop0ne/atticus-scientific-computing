"""Bounded stdin/stdout transport for the reviewed Windows developer fixtures."""
from contextlib import ExitStack, contextmanager, nullcontext
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import select
import socket
import sys
import tempfile
import threading
import time

from . import dev_windows_appcontainer as container
from . import dev_windows_combined as combined
from . import dev_windows_job as jobs
from .contracts import ContractError, decode_request, fields, require, unique_object
from .dev_windows_loopback_audit import observe_loopback_block
from .dev_windows_python_child import fixed_request
from .dev_windows_staging import stage_python
from .dev_worker import _check_math
from .resources import plan_resources

CASES = ("add", "multiply", "divide", "gcd", "wide", "division_zero", "overflow")
_MODES = {"arithmetic": "structured", "wait": "structured-wait",
          "cancel-after-ready": "structured-wait", "flood": "structured-flood", "network": "structured-network"}
_READY = b"ASC1"
_BOUNDARY_GATE = b"ASC:OUTPUT-BUDGET\n"
_BOUNDARY_MODES = ("output-at-limit", "output-over-limit")
_read_stdout = jobs._read_output


def transport_request(case):
    """Return the public synthetic request bytes for a named reviewed fixture."""
    require(type(case) is str and case in CASES, "Unknown transport fixture")
    if case in CASES[:4]:
        return fixed_request(case)
    request = decode_request(fixed_request("divide" if case == "division_zero" else "multiply"))
    request["request_id"] = "transport-" + case.replace("_", "-")
    if case == "division_zero":
        request["arguments"]["b"] = {"type": "integer", "value": "0"}
    elif case == "wide":
        request["arguments"] = {
            "a": {"type": "rational", "numerator": "-" + "9" * 60, "denominator": "2"},
            "b": {"type": "integer", "value": "1" + "0" * 60 + "1"},
        }
    else:
        request["arguments"] = {k: {"type": "integer", "value": "9" * 128} for k in ("a", "b")}
    return json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8")


class _Pipes:
    def __init__(self, owned):
        def pair():
            read, write = os.pipe()
            return (owned.enter_context(os.fdopen(read, "rb", buffering=0)),
                    owned.enter_context(os.fdopen(write, "wb", buffering=0)))
        self.child_in, self.sender = pair()
        self.reader, self.child_out = pair()
        self.diagnostics, self.child_err = pair()
        self.sent = 0
        self.thread = None

    @contextmanager
    def child_handles(self):
        """Limit inheritance to the child's three standard-stream endpoints at creation."""
        import msvcrt
        handles = [msvcrt.get_osfhandle(f.fileno()) for f in (self.child_in, self.child_out, self.child_err)]
        try:
            for handle in handles:
                os.set_handle_inheritable(handle, True)
            yield handles
        finally:
            self.child_in.close()
            self.child_out.close()
            self.child_err.close()

    def send(self, payload, *, prefix=b""):
        # An input frame can exceed the pipe capacity. The supervisor stays
        # responsive while this bounded writer blocks. Job exit closes its peer.
        frame = prefix + len(payload).to_bytes(4, "little") + payload

        def write():
            try:
                while self.sent < len(frame):
                    count = self.sender.write(frame[self.sent:])
                    if not count:
                        break
                    self.sent += count
            except OSError:
                pass  # The supervisor compares sent bytes and the child reply.
            finally:
                self.sender.close()
        self.thread = threading.Thread(target=write, daemon=True)
        self.thread.start()

    def finish(self):
        if self.thread is not None:
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                raise container._Unavailable("PIPE_WRITER_UNREAPED")


def _positive(listener, marker):
    """Confirm the broker can still read the same marker and use the same endpoint."""
    if marker.read_bytes() != b"*":
        raise container._Unavailable("MARKER_POSITIVE_CONTROL")
    with socket.create_connection(listener.getsockname(), timeout=1):
        if not select.select([listener], [], [], 1)[0]:
            raise container._Unavailable("LOOPBACK_POSITIVE_CONTROL")
        peer, _ = listener.accept()
        peer.close()
    return True


def _startup_summary(data, executable):
    """Publish exception classes, module names and basenames only, never stderr."""
    text = data[:8192].decode("ascii", errors="replace")
    summary = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    warning = f"Failed to find real location of {executable}".encode("utf-8")
    if data in (warning + b"\r\n", warning + b"\n"):
        summary["classification"] = "CPYTHON_STAGED_EXECUTABLE_REALPATH_WARNING"
        return summary
    summary["classification"] = "UNRECOGNIZED_STDERR"
    classes = re.findall(r"(?:^|\n)([A-Za-z_]{1,48}(?:Error|Warning|Exception)):", text)
    summary["exception_classes"] = classes[:6]
    missing = re.search(r"No module named ['\"]([A-Za-z_][A-Za-z0-9_.]{0,63})['\"]", text)
    if missing:
        summary["missing_module"] = missing.group(1)
    encoding = re.search(r"unknown encoding: ([A-Za-z0-9_-]{1,32})", text, re.IGNORECASE)
    if encoding:
        summary["missing_encoding"] = encoding.group(1)
    summary["frames"] = [{"file": match.group(1), "line": int(match.group(2))}
                         for match in re.finditer(r'File "[^"\n]*[\\/]([A-Za-z_][A-Za-z0-9_]{0,63}\.py)", line (\d{1,6})', text)][:8]
    summary["startup_messages"] = [label for literal, label in (
        ("Fatal Python error", "FATAL_PYTHON_ERROR"), ("Traceback (most recent call last)", "TRACEBACK"),
        ("Could not find platform", "PYTHON_PREFIX_LOOKUP"), ("init_stdio_encoding", "STDIO_ENCODING"),
        ("init_fs_encoding", "FILESYSTEM_ENCODING"), ("encodings module", "ENCODINGS_BOOTSTRAP"),
        ("ModuleNotFoundError", "MODULE_NOT_FOUND"), ("DLL load failed", "DLL_LOAD_FAILED"),
        ("PermissionError", "ACCESS_DENIED"), ("Could not find", "DEPENDENCY_NOT_FOUND"),
        ("Failed to find real location of ", "EXECUTABLE_REALPATH_LOOKUP")) if literal in text]
    return summary


def _boundary_offer(mode, diagnostic, executable, ceiling):
    """Allocate exact aggregate space after all runtime startup stderr has arrived."""
    require(mode in _BOUNDARY_MODES and diagnostic.endswith(_BOUNDARY_GATE), "Invalid boundary handshake")
    startup = diagnostic[:-len(_BOUNDARY_GATE)]
    if startup:
        require(_startup_summary(startup, executable)["classification"] == "CPYTHON_STAGED_EXECUTABLE_REALPATH_WARNING",
                "Unexpected startup diagnostic before boundary handshake")
    goal = ceiling + int(mode == "output-over-limit")
    budget = goal - len(diagnostic)
    require(36 <= budget <= ceiling + 1, "Invalid diagnostic byte allocation")
    return {"target_bytes": goal, "stderr_at_gate": len(diagnostic), "stdout_budget": budget, "input_control_bytes": 4}


def _observe(api, proc, native, job, pipes, executable, payload, cancel, start, deadline, row):
    """Drain separate result and diagnostic streams under one bounded output allowance."""
    import msvcrt
    usage, obs = row["usage"], row["observations"]
    out_handle = msvcrt.get_osfhandle(pipes.reader.fileno())
    err_handle = msvcrt.get_osfhandle(pipes.diagnostics.fileno())
    ceiling = row["limits"]["result_bytes"]
    data, diagnostic = bytearray(), bytearray()
    failure = None
    peak_job = peak_process = 0
    boundary = row["mode"] in _BOUNDARY_MODES
    if not boundary:
        pipes.send(payload)

    def drain():
        remaining = ceiling + 1 - len(data) - len(diagnostic)
        stdout = _read_stdout(pipes.reader, out_handle, native, remaining)
        data.extend(stdout)
        stderr = jobs._read_output(pipes.diagnostics, err_handle, native, remaining - len(stdout))
        diagnostic.extend(stderr)
        usage["stdout_bytes"], usage["stderr_bytes"] = len(data), len(diagnostic)
        usage["output_bytes"] = len(data) + len(diagnostic)
        if boundary and pipes.thread is None and diagnostic.endswith(_BOUNDARY_GATE):
            require(not data, "Unexpected bytes before boundary gate")
            offer = _boundary_offer(row["mode"], diagnostic, executable, ceiling)
            obs["output_boundary"] = offer
            pipes.send(payload, prefix=offer["stdout_budget"].to_bytes(4, "little"))
        if data.startswith(_READY):
            obs["ready"] = True
        return bool(stdout or stderr)

    while True:
        now = time.monotonic_ns()
        if (cancel is not None and cancel.is_set()) or (row["mode"] == "cancel-after-ready" and obs["ready"]):
            failure = "CANCELLED"
        elif now >= deadline:
            failure = "DEADLINE_EXCEEDED"
        if failure:
            break
        progress = drain()
        if usage["output_bytes"] > ceiling:
            failure = "OUTPUT_LIMIT_EXCEEDED"
            break
        state = api.WaitForSingleObject(proc.handle, 0)
        if state == 0:
            # A last write can race an empty peek made before signaled exit.
            if progress:
                continue
            if drain():
                if usage["output_bytes"] > ceiling:
                    failure = "OUTPUT_LIMIT_EXCEEDED"
                    break
                continue
            break
        if state != 258:
            raise container._Unavailable("TRANSPORT_WAIT", ct.get_last_error())
        sample = jobs._query(native, job, 9, jobs._ExtendedLimits)
        peak_job = max(peak_job, sample.PeakJobMemoryUsed)
        peak_process = max(peak_process, sample.PeakProcessMemoryUsed)
        if not progress:
            time.sleep(0.002)
    startup = diagnostic.removesuffix(_BOUNDARY_GATE) if boundary else diagnostic
    if startup:
        obs["startup_diagnostic"] = _startup_summary(startup, executable)
        if not failure and obs["startup_diagnostic"]["classification"] == "UNRECOGNIZED_STDERR":
            failure = "UNRECOGNIZED_STDERR"
    if not obs["ready"] and not failure:
        failure = "INVALID_WORKER_RECORD"
    elapsed = time.monotonic_ns() - start
    if not failure and start + elapsed > deadline:
        failure = "DEADLINE_EXCEEDED"
    usage["execution_wall_ns"] = elapsed
    if failure and api.WaitForSingleObject(proc.handle, 0) == 258:
        native.TerminateJobObject.argtypes = [ct.c_void_p, ct.c_uint32]
        native.TerminateJobObject.restype = ct.c_int32
        jobs._checked(native.TerminateJobObject(job, 125))
        obs["job_termination_requested"] = True
    if api.WaitForSingleObject(proc.handle, 5000) != 0:
        raise container._Unavailable("TRANSPORT_REAP")
    pipes.finish()
    usage["input_bytes"] = pipes.sent
    usage["worker_reaped"] = True
    exit_code = ct.c_uint32()
    container._checked(api.GetExitCodeProcess(proc.handle, ct.byref(exit_code)), "TRANSPORT_EXIT")
    terminal = jobs._query(native, job, 9, jobs._ExtendedLimits)
    usage.update(exit_code=exit_code.value, live_peak_process_memory_bytes=peak_process,
                 live_peak_job_memory_bytes=peak_job, peak_job_memory_bytes=max(peak_job, terminal.PeakJobMemoryUsed),
                 peak_process_memory_bytes=max(peak_process, terminal.PeakProcessMemoryUsed))
    # A signaled process can precede its removal from the Job accounting table.
    # Keep the Job handle open and require an actual zero readback during cleanup.
    cleanup_deadline = time.monotonic() + 5
    while True:
        obs["active_processes_after"] = jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses
        if obs["active_processes_after"] == 0:
            break
        if time.monotonic() >= cleanup_deadline:
            raise container._Unavailable("TRANSPORT_JOB_NOT_EMPTY")
        time.sleep(0.005)
    return bytes(data) if not failure else b"", failure


def _bound_reply(data, row):
    """Validate a complete bounded terminal frame and its exact-byte identity."""
    require(data.startswith(_READY) and len(data) >= 8, "Missing worker readiness or length")
    size = int.from_bytes(data[4:8], "little")
    require(0 < size == len(data) - 8, "Incomplete, oversized or trailing result")
    reply = json.loads(data[8:].decode("utf-8"), object_pairs_hook=unique_object)
    fields(reply, {"request_sha256", "output", "code", "controls"})
    require(reply["request_sha256"] == row["request_sha256"], "Child request digest mismatch")
    control = reply["controls"]
    expected = {"source_write_winerror", "marker_read_winerror", "network_outcome", "network_winerror"}
    if row["mode"] == "network":
        from .dev_windows_network import validate_probe
        fields(control, expected | {"tcp_source_port", "tcp_phase", "udp_probe", "netiso_probe"})
        validate_probe(control)
    else:
        fields(control, expected)
    require(all(type(control[key]) is int for key in ("source_write_winerror", "marker_read_winerror")),
            "Expected native file observations")
    net, error = control["network_outcome"], control["network_winerror"]
    require((net in ("WINSOCK_ERROR", "SOCKET_API_ERROR") and type(error) is int and error > 0)
            or (net in ("CONNECTED", "WAIT_EXPIRED") and error is None), "Invalid network observation")
    return reply


def _terminal(data, row, request):
    """Accept a complete result only after stage teardown and validated process controls."""
    reply = _bound_reply(data, row)
    control = reply["controls"]
    net, error = control["network_outcome"], control["network_winerror"]
    row["observations"]["child_controls"] = control
    if (control["source_write_winerror"] != 5 or control["marker_read_winerror"] != 5
            or net == "CONNECTED" or row["observations"]["restricted_loopback_accepted"]
            or row["observations"].get("network_probe", {}).get("udp") == "CONFIRMED_DELIVERY"):
        row.update(status="ERROR", code="ACCESS_CONTROL_UNVERIFIED")
        return
    row["filesystem"] = "STAGED_SOURCE_WRITE_AND_PRIVATE_MARKER_READ_DENIED"
    if (net == "WINSOCK_ERROR" and error == 10013
            and row["observations"]["restricted_loopback_accepted"] is False
            and row["observations"].get("positive_before") is True and row["observations"].get("positive_after") is True
            and row["observations"]["loopback_policy"]["status"] == "NOT_EXEMPT"):
        row["network"] = "IPV4_LOOPBACK_ACCESS_DENIED"
    else:
        row["network"] = "HOLD_PENDING_EXPLICIT_DENIAL"
    expected_error = {"division_zero": "INVALID_OPERATION", "overflow": "OUTPUT_LIMIT_EXCEEDED"}.get(row["case"])
    require(reply["code"] == expected_error, "Unexpected arithmetic status")
    if expected_error:
        require(reply["output"] is None, "Error response has output")
        row.update(worker_request_sha256=reply["request_sha256"], status="ERROR", code=expected_error)
    else:
        passed = _check_math(request, reply["output"])
        row["checks"].update(mathematical="PASS" if passed else "FAIL", numerical="NOT_APPLICABLE",
                             physical="NOT_APPLICABLE", empirical="NOT_APPLICABLE")
        row.update(worker_request_sha256=reply["request_sha256"], status="SUCCESS" if passed else "ERROR",
                   code=None if passed else "VERIFICATION_FAILED", output=reply["output"] if passed else None)


def _corroborate_loopback(row, port, executable):
    """Attribute a socket timeout only if the event service identifies this exact flow."""
    obs = row["observations"]
    reply = obs.get("child_controls", {})
    if (row["network"] != "HOLD_PENDING_EXPLICIT_DENIAL" or not row["worker_request_sha256"]
            or obs.get("positive_before") is not True or obs.get("positive_after") is not True
            or obs.get("restricted_loopback_accepted") is not False
            or obs.get("loopback_policy", {}).get("status") != "NOT_EXEMPT"
            or (reply.get("network_outcome"), reply.get("network_winerror"))
            not in (("WAIT_EXPIRED", None), ("WINSOCK_ERROR", 10060))):
        return
    options = {}
    if row["mode"] == "network":
        if reply.get("tcp_source_port") is None:
            return
        options["source_port"] = reply["tcp_source_port"]
    audit = observe_loopback_block(row["usage"]["worker_pid"], port, executable,
                                   obs["resume_utc_ns"], obs["reaped_utc_ns"], **options)
    obs["loopback_audit"] = audit
    if audit == {"status": "MATCHED", "event_id": 5157, "filter_origin": "AppContainer Loopback",
                 "native_error": None, "policy_modified": False}:
        row["network"] = "IPV4_LOOPBACK_WFP_BLOCK_OBSERVED"


def _launch(api, native, cwd, staged, sid, name, env, payload, cancel, row, *, guardian=None, inspect_suspended=None):
    limits, obs, usage = row["limits"], row["observations"], row["usage"]
    start = time.monotonic_ns()
    deadline = start + limits["wall_time_ms"] * 1_000_000
    data, failure = b"", None
    with ExitStack() as owned:
        pipes = _Pipes(owned)
        job = jobs._checked(native.CreateJobObjectW(None, None))
        owned.callback(lambda: jobs._checked(native.CloseHandle(job)))
        jobs._configure(native, job)
        if limits["memory_bytes"] != jobs.MEMORY_LIMIT_BYTES:
            raise container._Unavailable("FIXTURE_MEMORY_LIMIT_MISMATCH")

        def before_resume(_api, proc):
            digest = combined._attach_measured_job(native, proc, job, staged.executable, obs, usage, deadline)
            if digest != staged.identity["files_sha256"]["python.exe"]:
                raise container._Unavailable("STAGED_PROGRAM_IDENTITY_MISMATCH")
            row["identity"] = {"program_sha256": digest, "stage_manifest_sha256": staged.identity["manifest_sha256"],
                               "python_version": platform.python_version()}
            if guardian is not None:
                manifest = staged.identity["files_sha256"]
                row["identity"].update(child_sha256=manifest["asc/dev_windows_default_child.py"],
                                       backend_sha256=manifest["asc/dev_arithmetic.py"])
                if inspect_suspended is None:
                    raise container._Unavailable("DEFAULT_SUSPENDED_CANARY_UNVERIFIED")
                inspect_suspended(proc)
                guardian.before_resume(staged, row["filter_control"], row)
            obs["resume_utc_ns"] = time.time_ns()

        def wait_for_exit(context, proc):
            nonlocal data, failure
            data, failure = _observe(context, proc, native, job, pipes, staged.executable, payload, cancel, start, deadline, row)
            obs["reaped_utc_ns"] = time.time_ns()

        def after_stop(context, proc):
            # Executed by the native process owner's ExitStack after _stop_process,
            # before either process handle or the outer policy context is closed.
            guardian.ensure_stopped(context, native, proc, job)
            obs["active_processes_after"] = 0
            usage["worker_reaped"] = True
            guardian.after_reap(staged, row["filter_control"], context, native, proc, job)

        command = _MODES.get(row["mode"])
        callbacks = {}
        if guardian is not None:
            command = {"arithmetic": "structured-default", "wait": "structured-default-wait",
                       "cancel-after-ready": "structured-default-wait", "flood": "structured-default-flood",
                       "memory": "structured-default-memory", "output-at-limit": "structured-default-at-limit",
                       "output-over-limit": "structured-default-over-limit"}[row["mode"]]
            callbacks["after_stop"] = after_stop
        try:
            exit_code = container._launch_confined(api, env, cwd, obs, sid, name, workload="transport",
                                                  case=command, pipes=pipes, staged=staged,
                                                  before_resume=before_resume, wait_for_exit=wait_for_exit, **callbacks)
        finally:
            pipes.finish()  # launcher has stopped and waited for any child on failure
            usage["wall_ns"] = time.monotonic_ns() - start
        if usage["exit_code"] != exit_code or not usage["worker_reaped"]:
            raise container._Unavailable("TRANSPORT_EXIT_UNVERIFIED")
        if guardian is not None and not failure and row["mode"] == "output-at-limit":
            combined._verify_process_evidence(obs, usage)
            received = hashlib.sha256(payload).digest()
            if (exit_code != 0 or usage["input_bytes"] != 8 + len(payload)
                    or usage["output_bytes"] != limits["result_bytes"] or not data.startswith(_READY + received)
                    or data[36:] != b"X" * (len(data) - 36)):
                raise container._Unavailable("DEFAULT_OUTPUT_BOUNDARY_UNVERIFIED")
            obs["output_boundary"]["worker_request_sha256"] = received.hex()
            return b"", "OUTPUT_AT_LIMIT_VERIFIED"
        if guardian is not None and not failure and row["mode"] == "memory":
            combined._verify_process_evidence(obs, usage)
            if exit_code == 133 and data == _READY and usage["input_bytes"] == 4 + len(payload):
                obs["requested_allocation_bytes"] = limits["memory_bytes"]
                return b"", "MEMORY_ALLOCATION_REFUSED"
            raise container._Unavailable("DEFAULT_MEMORY_LIMIT_UNVERIFIED")
        if not failure:
            combined._verify_process_evidence(obs, usage)
            if (not row["identity"] or not obs["ready"] or usage["input_bytes"] != 4 + len(payload)
                    or exit_code != 0 or row["mode"] not in ("arithmetic", "network")):
                raise container._Unavailable("TRANSPORT_EVIDENCE_INCOMPLETE")
        return data, failure


@contextmanager
def _worker_filters(staged, listener, udp, evidence):
    """Require two live, distinct native filter readbacks and verified removal."""
    from .dev_windows_control_filter import ControlFilterError, controlled_worker_loopback

    try:
        with controlled_worker_loopback(staged, listener, udp, evidence):
            filters = evidence.get("filters", {})
            ids = [filters.get(key, {}).get("filter_id") for key in ("tcp", "udp")]
            if (evidence.get("status") != "ACTIVE" or not all(type(i) is int and 0 < i < 2**64 for i in ids)
                    or ids[0] == ids[1]
                    or any(filters[key].get("readback_verified") is not True for key in ("tcp", "udp"))):
                raise container._Unavailable("WORKER_FILTER_READBACK")
            yield
    except ControlFilterError as exc:
        evidence["error"] = {"operation": exc.operation, "native_error": exc.native_error}
        raise container._Unavailable(exc.operation, exc.native_error) from exc
    if (evidence.get("status") != "REMOVED" or evidence.get("session_closed") is not True
            or evidence.get("cleanup_verified") is not True
            or any(evidence["filters"][key].get("removal_verified") is not True for key in ("tcp", "udp"))):
        raise container._Unavailable("WORKER_FILTER_CLEANUP")


def _filter_observations(row, controls, executable):
    """Query only this verified worker's two attempted flows and installed filter IDs."""
    from .dev_windows_wfp import observe_calibration_drop

    obs = row["observations"]
    probe = obs["network_probe"]
    flows = obs["filtered_flows"] = {}
    udp = controls["udp_probe"]
    tcp_attempt = ((controls["tcp_phase"] == "WAIT" and controls["network_outcome"] == "WAIT_EXPIRED")
                   or (controls["tcp_phase"] == "CONNECT" and controls["network_outcome"] == "WINSOCK_ERROR"
                       and controls["network_winerror"] in (10013, 10060)))
    udp_attempt = (udp["socket_phase"] == "SEND" and (udp["outcome"] == "SENT"
                   or udp["outcome"] == "WINSOCK_ERROR" and udp["winerror"] in (10013, 10060)))
    for label, protocol, source, attempted, received, positive in (
            ("tcp", 6, controls["tcp_source_port"], tcp_attempt,
             obs["restricted_loopback_accepted"], obs["positive_before"] and obs["positive_after"]),
            ("udp", 17, udp["source_port"], udp_attempt,
             probe["udp_received"], probe["udp_positive_before"] and probe["udp_positive_after"])):
        destination = probe[label + "_destination_port"]
        filter_id = row["filter_control"]["filters"][label]["filter_id"]
        pid, begin, end = row["usage"]["worker_pid"], obs["resume_utc_ns"], obs["reaped_utc_ns"]
        query = {"pid": pid, "protocol": protocol, "source_port": source, "dest_port": destination,
                 "start_utc_ns": begin, "end_utc_ns": end, "filter_id": filter_id}
        telemetry = None
        if (attempted and positive is True and received is False and type(source) is int
                and 0 < source <= 65535 and obs["loopback_policy"]["status"] == "NOT_EXEMPT"):
            telemetry = observe_calibration_drop(executable, pid, protocol, source, destination, begin, end, filter_id,
                                                 wait_for_audit=True)
        flows[label] = {"query": query, "telemetry": telemetry}


def run_filtered_arithmetic_trial(*, disposable_runner=False):
    """Measure fixed 1/2 + (−1/3) with two temporary, per-executable loopback blocks."""
    return _run_structured_trial(transport_request("add"), mode="network", cancel=None, audit_flows=False,
                                 filtered=True, disposable_runner=disposable_runner)


def run_structured_trial(payload, *, mode="arithmetic", cancel=None, audit_flows=False):
    """Run one reviewed synthetic fixture, preserving exact caller byte identity.

    Malformed or off-fixture input raises ContractError. Controls and statuses
    represent this diagnostic process; general Windows dispatch stays closed.
    """
    return _run_structured_trial(payload, mode=mode, cancel=cancel, audit_flows=audit_flows,
                                 filtered=False, disposable_runner=False)


def _run_structured_trial(payload, *, mode, cancel, audit_flows, filtered, disposable_runner):
    request = decode_request(payload)
    require(type(mode) is str and mode in _MODES, "Unknown developer probe")
    require(type(audit_flows) is bool and (not audit_flows or mode == "network"),
            "Per-flow audit requires the fixed network probe")
    case = next((k for k in CASES if request == decode_request(transport_request(k))), None)
    require(case is not None, "Request outside fixed Windows diagnostic fixtures")
    network_mode = mode == "network"
    if network_mode:
        require(payload == transport_request("add"), "Network probe requires its exact fixed request")
    limits = plan_resources(payload)["effective_limits"]
    obs = {"ready": False, "job_termination_requested": False}
    usage = {"worker_pid": None, "worker_reaped": False, "input_bytes": 0, "output_bytes": 0,
             "stdout_bytes": 0, "stderr_bytes": 0, "wall_ns": None, "execution_wall_ns": None, "exit_code": None}
    row = {"schema_version": 1, "scope": "WINDOWS_STRUCTURED_TRANSPORT_TRIAL", "case": case, "mode": mode,
           "status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM", "limits": limits, "usage": usage,
           "observations": obs, "identity": {}, "request_sha256": hashlib.sha256(payload).hexdigest(),
           "worker_request_sha256": None, "output": None,
           "checks": dict.fromkeys(("mathematical", "numerical", "physical", "empirical"), "NOT_RUN"),
           "cleanup_completed": False, "filesystem": "UNVERIFIED", "network": "UNVERIFIED",
           "production_enabled": False, "windows_dispatch_enabled": False, "untrusted_execution": False}
    if filtered:
        require(network_mode and payload == transport_request("add"), "Invalid filtered arithmetic fixture")
        row.update(scope="WINDOWS_FILTERED_ARITHMETIC_TRIAL", filter_experiment="FIXED_FILTERED_ARITHMETIC",
                   filter_control={})
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64") or ct.sizeof(ct.c_void_p) != 8:
        return row
    if not container._pinned_runtime():
        row["code"] = "UNSUPPORTED_RUNTIME"
        return row
    if filtered:
        from .dev_windows_control_filter import hosted_worker_filter_allowed
        if disposable_runner is not True:
            row["code"] = "FILTER_EXPERIMENT_NOT_SELECTED"
            return row
        if not hosted_worker_filter_allowed():
            row["code"] = "FILTER_HOST_UNAVAILABLE"
            return row
    if cancel is not None and cancel.is_set():
        row.update(status="CANCELLED", code="CANCELLED")
        return row
    try:
        api, native = container._WinAPI(), jobs._native()
        directory = ct.create_unicode_buffer(32768)
        if not 0 < api.GetSystemDirectoryW(directory, len(directory)) < len(directory):
            raise container._Unavailable("SYSTEM_DIRECTORY")
        cwd = Path(directory.value)
        with ExitStack() as sockets, tempfile.TemporaryDirectory(prefix="asc-io-") as temp:
            listener = sockets.enter_context(socket.socket(socket.AF_INET))
            marker = Path(temp) / "marker.bin"
            marker.write_bytes(b"*")
            listener.bind(("127.0.0.1", 0))
            listener.listen(3)
            port = listener.getsockname()[1]
            obs["positive_before"] = _positive(listener, marker)
            env = {"SystemRoot": str(cwd.parent), "ASC_MARKER": str(marker),
                   "ASC_PORT": str(port)}
            if network_mode:
                from . import dev_windows_network as network
                udp = sockets.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                udp.bind(("127.0.0.1", 0))
                obs["network_probe"] = {"udp_positive_before": network.udp_positive(udp)}
                if audit_flows or filtered:
                    obs["network_probe"].update(tcp_destination_port=listener.getsockname()[1],
                                                udp_destination_port=udp.getsockname()[1])
                env["ASC_UDP_PORT"] = str(udp.getsockname()[1])
            with container._temporary_profile(api) as (sid, name):
                with stage_python(sid, name, structured=True, network_probe=network_mode) as staged:
                    if not staged.identity["pre_launch_readback"]:
                        raise container._Unavailable("STAGE_PRE_LAUNCH_UNVERIFIED")
                    filtering = (_worker_filters(staged, listener, udp, row["filter_control"])
                                 if filtered else nullcontext())
                    with filtering:
                        data, failure = _launch(api, native, cwd, staged, sid, name, env, payload, cancel, row)
                        if network_mode and not failure:
                            reply = _bound_reply(data, row)
                            obs["restricted_loopback_accepted"] = network.tcp_observation(
                                listener, reply["controls"]["tcp_source_port"])
                            obs["positive_after"] = _positive(listener, marker)
                            network.measure(row, reply["controls"], staged.executable, sid, port, udp, audit_flows=audit_flows)
                            if filtered:
                                files = staged.identity["files_sha256"]
                                row["identity"].update(child_sha256=files["asc/dev_windows_python_child.py"],
                                                       backend_sha256=files["asc/dev_arithmetic.py"])
                                _filter_observations(row, reply["controls"], staged.executable)
            if not staged.identity["post_run_readback"]:
                raise container._Unavailable("STAGE_POST_RUN_UNVERIFIED")
            obs["stage_pre_post_verified"] = True
            if not network_mode or failure:
                obs["restricted_loopback_accepted"] = container._accept_pending(listener, 0)
                obs["positive_after"] = _positive(listener, marker)
        row["cleanup_completed"] = True
        if failure:
            row.update(status="CANCELLED" if failure == "CANCELLED" else "ERROR", code=failure)
        else:
            _terminal(data, row, request)
            _corroborate_loopback(row, port, staged.executable)
    except container._Unavailable as failure:
        row.update(code=failure.step, native_error=failure.error)
    except (KeyError, UnicodeError, TypeError, ValueError, RecursionError):
        row.update(status="ERROR", code="INVALID_WORKER_RECORD", output=None, worker_request_sha256=None)
    except (OSError, AttributeError) as failure:
        row.update(code="CONTROL_UNAVAILABLE", native_error=getattr(failure, "winerror", None))
    return row
