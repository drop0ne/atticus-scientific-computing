"""Calibrate Windows loopback observations on a disposable staged application."""
from contextlib import ExitStack
import ctypes
import json
import os
import platform
import select
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

from . import dev_windows_appcontainer as container
from . import dev_windows_combined as combined
from . import dev_windows_job as jobs
from .dev_windows_staging import stage_python
from .dev_windows_transport import _startup_summary


_TAGS = {"baseline": b"B", "blocked": b"F", "restored": b"R"}


def _packet(endpoint, stream, tag, source_port):
    """Require both the phase marker and the actual child socket's source endpoint."""
    if not select.select([endpoint], [], [], 0.10)[0]:
        return False
    if stream:
        peer, source = endpoint.accept()
        with peer:
            peer.settimeout(0.25)
            try:
                data = bytearray()
                while len(data) <= 9:
                    fragment = peer.recv(10 - len(data))
                    if not fragment:
                        break
                    data.extend(fragment)
            except (TimeoutError, OSError):
                return None
        marker = b"ASC-TCP-" + tag
    else:
        data, source = endpoint.recvfrom(64)
        marker = b"ASC-UDP-" + tag
    if data == marker and source == ("127.0.0.1", source_port):
        return True
    return None


def _finish(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)


def _record_flow(raw, stream, port):
    if not isinstance(raw, list) or len(raw) != 4:
        raise container._Unavailable("CALIBRATION_CHILD_FRAME")
    source, outcome, error, phase = raw
    if source is not None and not (type(source) is int and 0 < source <= 65535):
        raise container._Unavailable("CALIBRATION_SOURCE_PORT")
    end = "CONNECT" if stream else "SEND"
    valid = ((outcome == ("CONNECTED" if stream else "SENT") and phase == end and error is None and source)
             or (stream and outcome == "WAIT_EXPIRED" and phase == "WAIT" and error is None and source)
             or (outcome == "WINSOCK_ERROR" and phase == end and type(error) is int and error > 0 and source)
             or (outcome == "SOCKET_API_ERROR" and phase in ("CREATE", "BIND", "WAIT", "QUERY", "WRITE")
                 and type(error) is int and error > 0))
    if not valid:
        raise container._Unavailable("CALIBRATION_FLOW_FRAME")
    return {"source_port": source, "dest_port": port, "outcome": outcome, "winerror": error,
            "phase": phase, "observed": None, "filter_id": None, "telemetry": None}


def _ordinary_token(api, process):
    token = ctypes.c_void_p()
    container._checked(api.OpenProcessToken(process, 0x0008, ctypes.byref(token)), "CONTROL_TOKEN_OPEN")
    try:
        flag, size = ctypes.c_uint32(), ctypes.c_uint32()
        container._checked(api.GetTokenInformation(token, 29, ctypes.byref(flag), ctypes.sizeof(flag),
                                                   ctypes.byref(size)), "CONTROL_TOKEN_READ")
        if size.value != ctypes.sizeof(flag) or flag.value != 0:
            raise container._Unavailable("CONTROL_TOKEN_NOT_ORDINARY")
    finally:
        container._checked(api.CloseHandle(token), "CONTROL_TOKEN_CLOSE")


def _phase(api, stage, name, tcp, udp):
    """Verify job and process image before releasing the fixed child's input gate."""
    import msvcrt
    native = jobs._native()
    ports = [endpoint.getsockname()[1] for endpoint in (tcp, udp)]
    # Stage creation verified that this is the pinned base interpreter.
    script = stage.executable.parent / "asc" / "dev_windows_block_child.py"
    args = [str(stage.executable), "-I", "-S", "-B", "-X", "utf8", str(script), name, *map(str, ports)]
    with ExitStack() as owned:
        job = jobs._checked(native.CreateJobObjectW(None, None))
        owned.callback(lambda: jobs._checked(native.CloseHandle(job)))
        jobs._configure(native, job)
        child = owned.enter_context(subprocess.Popen(
            args, cwd=stage.executable.parent, env={"SystemRoot": os.environ["SystemRoot"]},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True,
            creationflags=subprocess.CREATE_NO_WINDOW))
        owned.callback(_finish, child)
        handle = SimpleNamespace(handle=int(child._handle), pid=child.pid)
        pid, image = combined._image_identity(native, handle, stage.executable)
        controls = jobs._assign(child, job, native)
        _ordinary_token(api, handle.handle)
        if (image != stage.identity["files_sha256"]["python.exe"]
                or jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses != 1):
            raise container._Unavailable("CALIBRATION_PROCESS_IDENTITY")
        read_handle = msvcrt.get_osfhandle(child.stdout.fileno())
        err_handle = msvcrt.get_osfhandle(child.stderr.fileno())
        begin = time.time_ns()
        deadline = time.monotonic() + 2
        child.stdin.write(b"1")
        child.stdin.close()
        data, diagnostic = bytearray(), bytearray()

        def drain():
            stdout = jobs._read_output(child.stdout, read_handle, native, 1025 - len(data))
            stderr = jobs._read_output(child.stderr, err_handle, native, 2049 - len(diagnostic))
            data.extend(stdout)
            diagnostic.extend(stderr)
            if len(data) > 1024 or len(diagnostic) > 2048:
                raise container._Unavailable("CALIBRATION_OUTPUT_LIMIT")
            return bool(stdout or stderr)

        while time.monotonic() < deadline:
            progress = drain()
            if not progress and child.poll() is not None:
                # Recheck both pipes after observed process exit.
                if drain():
                    continue
                break
            if not progress:
                time.sleep(0.002)
        else:
            raise container._Unavailable("CALIBRATION_DEADLINE")
        end = time.time_ns()
        summary = _startup_summary(diagnostic, stage.executable) if diagnostic else None
        if child.returncode != 0 or summary and summary["classification"] == "UNRECOGNIZED_STDERR":
            failure = container._Unavailable("CALIBRATION_CHILD_EXIT" if child.returncode else "CALIBRATION_STDERR",
                                              child.returncode)
            failure.diagnostic = summary
            raise failure
        # A signaled process may briefly remain in the job's accounting table.
        accounting_deadline = time.monotonic() + 2
        while jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses:
            if time.monotonic() >= accounting_deadline:
                raise container._Unavailable("CALIBRATION_JOB_NOT_EMPTY")
            time.sleep(0.005)
        results = json.loads(data)
        if not isinstance(results, list) or len(results) != 2:
            raise container._Unavailable("CALIBRATION_CHILD_FRAME")
        row = {"pid": pid, "is_appcontainer": False, "program_sha256": image, "job_controls": controls, "start_utc_ns": begin,
               "end_utc_ns": end, "worker_reaped": True, "job_active_after": 0, "exit_code": child.returncode}
        for index, (label, endpoint) in enumerate((("tcp", tcp), ("udp", udp))):
            flow = _record_flow(results[index], label == "tcp", ports[index])
            flow["observed"] = _packet(endpoint, label == "tcp", _TAGS[name], flow["source_port"])
            row[label] = flow
        return row


def _delivered(row):
    return all(row.get(k, {}).get("observed") is True for k in ("tcp", "udp"))


def _known_drops(flow):
    """Separate an endpoint access error from same-filter telemetry calibration."""
    sensor = flow["telemetry"] or {}
    matching_sensor = False
    for name in ("wfp", "security_5157"):
        item = sensor.get(name, {})
        if (sensor.get("read_only") is True and item.get("status") == "MATCHED"
                and type(item.get("matched_filter_id")) is int and item["matched_filter_id"] == flow["filter_id"]
                and item.get("native_error") is None and (name != "wfp" or item.get("event_type") == "CLASSIFY_DROP")):
            matching_sensor = True
    endpoint_denied = (flow["outcome"] == "WINSOCK_ERROR" and flow["winerror"] == 10013
                       and flow["phase"] in ("CONNECT", "SEND"))
    attempted = (endpoint_denied or flow["outcome"] in ("WAIT_EXPIRED", "SENT")
                 or flow["outcome"] == "WINSOCK_ERROR" and flow["winerror"] == 10060)
    unseen = flow["observed"] is False
    return unseen and (endpoint_denied or attempted and matching_sensor), unseen and attempted and matching_sensor


def run_block_control(*, disposable_runner=False, wait_for_audit=False):
    """Measure one known WFP block on an explicitly chosen disposable Windows runner."""
    row = {"scope": "DISPOSABLE_WINDOWS_KNOWN_BLOCK", "status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM",
           "identity": {}, "phases": {}, "filter_control": {}, "cleanup_completed": False}
    if (sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8
            or platform.machine().lower() not in ("amd64", "x86_64")):
        return row
    if disposable_runner is not True:
        row["code"] = "DISPOSABLE_CONTROL_NOT_SELECTED"
        return row
    if not container._pinned_runtime():
        row["code"] = "UNSUPPORTED_RUNTIME"
        return row
    from .dev_windows_control_filter import ControlFilterError, controlled_loopback
    from .dev_windows_wfp import observe_calibration_drop
    try:
        api = container._WinAPI()
        with (socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp,
              socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp,
              container._temporary_profile(api) as (sid, name),
              stage_python(sid, name, structured=True, calibration=True) as stage):
            for endpoint in (tcp, udp):
                endpoint.bind(("127.0.0.1", 0))
            tcp.listen(2)
            row["identity"] = {"program_sha256": stage.identity["files_sha256"]["python.exe"],
                               "stage_manifest_sha256": stage.identity["manifest_sha256"],
                               "child_sha256": stage.identity["files_sha256"]["asc/dev_windows_block_child.py"]}
            phases = row["phases"]
            phases["baseline"] = _phase(api, stage, "baseline", tcp, udp)
            if not _delivered(phases["baseline"]):
                raise container._Unavailable("BASELINE_DELIVERY_UNVERIFIED")
            try:
                with controlled_loopback(stage, tcp, udp, row["filter_control"]):
                    blocked = phases["blocked"] = _phase(api, stage, "blocked", tcp, udp)
                    for label, protocol in (("tcp", 6), ("udp", 17)):
                        flow = blocked[label]
                        filter_id = row["filter_control"]["filters"][label]["filter_id"]
                        flow["filter_id"] = filter_id
                        if flow["source_port"] is not None:
                            flow["telemetry"] = observe_calibration_drop(
                                stage.executable, blocked["pid"], protocol, flow["source_port"], flow["dest_port"],
                                blocked["start_utc_ns"], blocked["end_utc_ns"], filter_id,
                                wait_for_audit=wait_for_audit)
            except ControlFilterError as error:
                row["filter_error"] = {"operation": error.operation, "native_error": error.native_error}
                row.update(code=error.operation, native_error=error.native_error)
            finally:
                phases["restored"] = _phase(api, stage, "restored", tcp, udp)
        row["cleanup_completed"] = (stage.identity["post_run_readback"] is True and not stage.executable.exists()
                                    and row["filter_control"].get("cleanup_verified") is True)
        if not row["cleanup_completed"]:
            row.update(status="HOLD", code="CLEANUP_UNVERIFIED")
        elif "blocked" in phases:
            blocked = phases["blocked"]
            for label in ("tcp", "udp"):
                blocked[label]["known_block_observed"], blocked[label]["telemetry_verified"] = _known_drops(blocked[label])
            if not _delivered(phases["restored"]):
                row.update(status="HOLD", code="RESTORED_DELIVERY_UNVERIFIED")
            elif not all(blocked[k]["known_block_observed"] for k in ("tcp", "udp")):
                row.update(status="HOLD", code="KNOWN_BLOCK_UNVERIFIED")
            elif not all(blocked[k]["telemetry_verified"] for k in ("tcp", "udp")):
                row.update(status="HOLD", code="CALIBRATION_TELEMETRY_UNVERIFIED")
            else:
                row.update(status="PASS", code=None)
    except container._Unavailable as error:
        row.update(code=error.step, native_error=error.error)
        if getattr(error, "diagnostic", None):
            row["child_diagnostic"] = error.diagnostic
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        row.update(code="CALIBRATION_UNAVAILABLE", native_error=getattr(error, "winerror", None))
    return row
