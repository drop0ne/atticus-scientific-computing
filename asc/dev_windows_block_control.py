"""Calibrate Windows loopback observations on a disposable staged application."""
from contextlib import ExitStack
import ctypes
import hashlib
import json
import os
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


# The script and destinations are fixed by this broker. No module search path,
# source, address, program, or port is accepted by the public entry point.
_CHILD = r"""
import _socket as ws
from contextlib import closing
import json
from select import select
import sys

if sys.stdin.buffer.read(2) != b'1':
    raise SystemExit(2)
tag = {'baseline': b'B', 'blocked': b'F', 'restored': b'R'}[sys.argv[1]]
def probe(stream, port):
    phase, source = 'CREATE', None
    try:
        with closing(ws.socket(ws.AF_INET, ws.SOCK_STREAM if stream else ws.SOCK_DGRAM)) as s:
            phase = 'BIND'
            s.bind(('127.0.0.1', 0))
            source = s.getsockname()[1]
            s.setblocking(False)
            if stream:
                phase = 'CONNECT'
                error = s.connect_ex(('127.0.0.1', port))
                if error in (10035, 10036, 10037):
                    phase = 'WAIT'
                    _, write, failed = select([], [s], [s], 0.35)
                    if not write and not failed:
                        return [source, 'WAIT_EXPIRED', None, phase]
                    phase = 'QUERY'
                    error = s.getsockopt(ws.SOL_SOCKET, ws.SO_ERROR)
                    phase = 'CONNECT'
                if error:
                    return [source, 'WINSOCK_ERROR', error, phase]
                phase = 'WRITE'
                if s.send(b'ASC-TCP-' + tag) != 9:
                    raise SystemExit(3)
                return [source, 'CONNECTED', None, 'CONNECT']
            phase = 'SEND'
            if s.sendto(b'ASC-UDP-' + tag, ('127.0.0.1', port)) != 9:
                raise SystemExit(4)
            return [source, 'SENT', None, phase]
    except OSError as error:
        outcome = 'WINSOCK_ERROR' if phase in ('CONNECT', 'SEND') else 'SOCKET_API_ERROR'
        return [source, outcome, error.winerror, phase]
print(json.dumps([probe(True, int(sys.argv[2])), probe(False, int(sys.argv[3]))]))
"""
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


def _phase(stage, name, tcp, udp):
    """Verify job and process image before releasing the fixed child's input gate."""
    import msvcrt
    native = jobs._native()
    ports = [endpoint.getsockname()[1] for endpoint in (tcp, udp)]
    # Stage creation verified that this is the pinned base interpreter.
    args = [str(stage.executable), "-I", "-S", "-B", "-X", "utf8", "-c", _CHILD, name, *map(str, ports)]
    with ExitStack() as owned:
        job = jobs._checked(native.CreateJobObjectW(None, None))
        owned.callback(lambda: jobs._checked(native.CloseHandle(job)))
        jobs._configure(native, job)
        child = owned.enter_context(subprocess.Popen(
            args, cwd=stage.executable.parent, env={"SystemRoot": os.environ["SystemRoot"]},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, close_fds=True,
            creationflags=subprocess.CREATE_NO_WINDOW))
        owned.callback(_finish, child)
        handle = SimpleNamespace(handle=int(child._handle), pid=child.pid)
        pid, image = combined._image_identity(native, handle, stage.executable)
        controls = jobs._assign(child, job, native)
        if (image != stage.identity["files_sha256"]["python.exe"]
                or jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses != 1):
            raise container._Unavailable("CALIBRATION_PROCESS_IDENTITY")
        read_handle = msvcrt.get_osfhandle(child.stdout.fileno())
        begin = time.time_ns()
        deadline = time.monotonic() + 2
        child.stdin.write(b"1")
        child.stdin.close()
        data = bytearray()
        while time.monotonic() < deadline:
            chunk = jobs._read_output(child.stdout, read_handle, native, 1025 - len(data))
            data.extend(chunk)
            if len(data) > 1024:
                raise container._Unavailable("CALIBRATION_OUTPUT_LIMIT")
            if not chunk and child.poll() is not None:
                # The final writer can complete between empty peek and process exit.
                tail = jobs._read_output(child.stdout, read_handle, native, 1025 - len(data))
                if tail:
                    data.extend(tail)
                    if len(data) > 1024:
                        raise container._Unavailable("CALIBRATION_OUTPUT_LIMIT")
                    continue
                break
            if not chunk:
                time.sleep(0.002)
        else:
            raise container._Unavailable("CALIBRATION_DEADLINE")
        end = time.time_ns()
        if child.returncode != 0:
            raise container._Unavailable("CALIBRATION_CHILD_EXIT", child.returncode)
        results = json.loads(data)
        if not isinstance(results, list) or len(results) != 2:
            raise container._Unavailable("CALIBRATION_CHILD_FRAME")
        row = {"pid": pid, "program_sha256": image, "job_controls": controls, "start_utc_ns": begin,
               "end_utc_ns": end, "worker_reaped": True, "exit_code": child.returncode}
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


def run_block_control(*, disposable_runner=False):
    """Measure one known WFP block on an explicitly chosen disposable Windows runner."""
    row = {"scope": "DISPOSABLE_WINDOWS_KNOWN_BLOCK", "status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM",
           "identity": {}, "phases": {}, "filter_control": {}, "cleanup_completed": False}
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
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
              stage_python(sid, name, structured=True) as stage):
            for endpoint in (tcp, udp):
                endpoint.bind(("127.0.0.1", 0))
            tcp.listen(2)
            row["identity"] = {"program_sha256": stage.identity["files_sha256"]["python.exe"],
                               "stage_manifest_sha256": stage.identity["manifest_sha256"],
                               "child_sha256": hashlib.sha256(_CHILD.encode("ascii")).hexdigest()}
            phases = row["phases"]
            phases["baseline"] = _phase(stage, "baseline", tcp, udp)
            if not _delivered(phases["baseline"]):
                raise container._Unavailable("BASELINE_DELIVERY_UNVERIFIED")
            try:
                with controlled_loopback(stage, tcp, udp, row["filter_control"]):
                    blocked = phases["blocked"] = _phase(stage, "blocked", tcp, udp)
                    for label, protocol in (("tcp", 6), ("udp", 17)):
                        flow = blocked[label]
                        filter_id = row["filter_control"]["filters"][label]["filter_id"]
                        flow["filter_id"] = filter_id
                        if flow["source_port"] is not None:
                            flow["telemetry"] = observe_calibration_drop(
                                stage.executable, blocked["pid"], protocol, flow["source_port"], flow["dest_port"],
                                blocked["start_utc_ns"], blocked["end_utc_ns"], filter_id)
            except ControlFilterError as error:
                row.update(code=error.operation, native_error=error.native_error)
            finally:
                phases["restored"] = _phase(stage, "restored", tcp, udp)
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
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        row.update(code="CALIBRATION_UNAVAILABLE", native_error=getattr(error, "winerror", None))
    return row
