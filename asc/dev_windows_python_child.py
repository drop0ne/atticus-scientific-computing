"""Fixed Windows developer fixtures and the private bounded worker protocol."""
import json
import os
import sys
from pathlib import Path

from asc.contracts import ContractError, MAX_REQUEST_BYTES, decode_request
from asc.dev_arithmetic import OutputLimitError, compute_trusted


# A missing denominator denotes the integer wire type, also for GCD inputs.
_CASES = {
    "add": ("math.rational.add", (1, 2), (-1, 3)),
    "multiply": ("math.rational.multiply", (-3, 5), (10, 9)),
    "divide": ("math.rational.divide", (4, None), (-6, 5)),
    "gcd": ("math.integer.gcd", (-84, None), (126, None)),
}


def _operand(pair):
    numerator, denominator = pair
    if denominator is None:
        return {"type": "integer", "value": str(numerator)}
    return {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}


def fixed_request(case_id):
    """Reconstruct the exact bytes of one reviewed arithmetic example."""
    if type(case_id) is not str or case_id not in _CASES:
        raise ValueError("Unknown fixed case")
    capability, a, b = _CASES[case_id]
    request = {
        "schema_version": "0.1", "request_id": "example-" + case_id,
        "capability_id": capability, "capability_revision": "1",
        "arguments": {"a": _operand(a), "b": _operand(b)}, "precision": {"mode": "exact"},
        "assumptions": [], "limits": {"wall_time_ms": 1000, "memory_bytes": 134217728},
    }
    return json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _scalar_frame(value):
    """Encode the actual scalar for the four fixed examples; reject overflow."""
    if value["type"] == "integer":
        n, d, tag = int(value["value"]), 1, 2
    elif value["type"] == "rational":
        n, d, tag = int(value["numerator"]), int(value["denominator"]), 1
    else:
        raise ValueError("Unknown fixed result type")
    if not -64 <= n <= 63 or not 1 <= d <= 255:
        raise ValueError("Result outside trial exit protocol")
    return 0x45000000 | ((n + 64) << 16) | (d << 8) | tag


def _file_access(path, desired_access):
    """Request an existing file handle, use no file bytes, return the native error."""
    import _winapi
    try:
        handle = _winapi.CreateFile(path, desired_access, 7, 0, 3, 0, 0)
    except OSError as exc:
        return exc.winerror
    _winapi.CloseHandle(handle)
    return 0


def _read_request(stream):
    """Require a single nonempty, bounded little-endian length frame and EOF."""
    header = stream.read(4)
    if len(header) != 4:
        raise ValueError("Missing request header")
    count = int.from_bytes(header, "little")
    if not 1 <= count <= MAX_REQUEST_BYTES:
        raise ValueError("Invalid request frame size")
    payload = stream.read(count)
    if len(payload) != count or stream.read(1):
        raise ValueError("Incomplete or trailing request frame")
    decode_request(payload)
    return payload


def _source_port(sock):
    """Return the OS-assigned port only when the socket reports literal IPv4 loopback."""
    try:
        host, port = sock.getsockname()
    except OSError:
        return None
    return port if host == "127.0.0.1" and 0 < port <= 65535 else None


def _loopback(port, *, bind_local=False):
    """Attempt one TCP connection to the broker's IPv4 loopback listener."""
    import _socket
    from select import select

    # The budget is an application wait, not evidence of an OS policy decision.
    try:
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
    except OSError as exc:
        return "SOCKET_API_ERROR", exc.winerror, None, "CREATE"
    phase = "SETUP"
    try:
        sock.setblocking(False)
        if bind_local:
            phase = "BIND"
            sock.bind(("127.0.0.1", 0))
        phase = "CONNECT"
        error = sock.connect_ex(("127.0.0.1", port))
        if error in (10035, 10036, 10037):  # Would-block / in-progress / already in progress.
            phase = "WAIT"
            _, writable, exceptional = select([], [sock], [sock], 0.1)
            if not writable and not exceptional:
                return "WAIT_EXPIRED", None, _source_port(sock), phase
            phase = "QUERY"
            error = sock.getsockopt(_socket.SOL_SOCKET, _socket.SO_ERROR)
        return ("WINSOCK_ERROR" if error else "CONNECTED"), (error or None), _source_port(sock), "CONNECT"
    except OSError as exc:
        outcome = "WINSOCK_ERROR" if phase == "CONNECT" else "SOCKET_API_ERROR"
        source_port = None if phase in ("SETUP", "BIND") else _source_port(sock)
        return outcome, exc.winerror, source_port, phase
    finally:
        sock.close()


def _udp_loopback(port):
    """Offer one fixed marker to the broker's IPv4 UDP socket; delivery is observed separately."""
    import _socket

    try:
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
    except OSError as exc:
        return {"outcome": "WINSOCK_ERROR", "socket_phase": "CREATE", "winerror": exc.winerror,
                "sent_bytes": 0, "source_port": None}
    phase = "SETUP"
    try:
        sock.setblocking(False)
        phase = "BIND"
        sock.bind(("127.0.0.1", 0))
        phase = "SEND"
        sent = sock.sendto(b"ASC-UDP-1", ("127.0.0.1", port))
        return {"outcome": "SENT", "socket_phase": "SEND", "winerror": None,
                "sent_bytes": sent, "source_port": _source_port(sock)}
    except OSError as exc:
        source_port = _source_port(sock) if phase == "SEND" else None
        return {"outcome": "WINSOCK_ERROR", "socket_phase": phase, "winerror": exc.winerror,
                "sent_bytes": 0, "source_port": source_port}
    finally:
        sock.close()


def _netiso_probe():
    """Ask Windows which capability the calling process lacks for literal 127.0.0.1.

    The API identifies a target host. It does not take a port, protocol or
    socket handle. A successful capability diagnosis is separate evidence
    from Winsock disposition or a correlated packet-filter event.
    """
    result = {"status": "UNAVAILABLE", "return_code": None, "netiso_error": None, "native_error": None}
    import ctypes
    try:
        firewall = ctypes.WinDLL("FirewallAPI.dll", use_last_error=True, winmode=0x800)
        diagnose = firewall.NetworkIsolationDiagnoseConnectFailureAndGetInfo
    except (OSError, AttributeError) as exc:
        result["native_error"] = getattr(exc, "winerror", None)
        return result
    diagnose.argtypes = (ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int))
    diagnose.restype = ctypes.c_uint32
    reason = ctypes.c_int(-1)
    rc = diagnose("127.0.0.1", ctypes.byref(reason))
    result["return_code"] = rc
    if rc == 0:
        result["netiso_error"] = reason.value
        if reason.value == 0:
            result["status"] = "NO_MISSING_CAPABILITY"
        elif reason.value in (1, 2, 3):
            result["status"] = "MISSING_CAPABILITY"
        else:
            result["status"] = "UNKNOWN_ENUM"
    return result


def _structured_reply(payload, controls):
    """Hash the received bytes, return the typed output or a bounded error code."""
    from _sha2 import sha256  # Built into the pinned Windows python314.dll.

    reply = {"request_sha256": sha256(payload).hexdigest(), "output": None,
             "code": None, "controls": controls}
    if (controls["source_write_winerror"] == 0 or controls["marker_read_winerror"] == 0
            or controls["network_outcome"] == "CONNECTED"):
        reply["code"] = "CONTROL_VIOLATION"
    elif controls["source_write_winerror"] != 5 or controls["marker_read_winerror"] != 5:
        reply["code"] = "CONTROL_UNAVAILABLE"
    else:
        try:
            reply["output"] = compute_trusted(payload)
        except OutputLimitError:
            reply["code"] = "OUTPUT_LIMIT_EXCEEDED"
        except ContractError:
            reply["code"] = "INVALID_OPERATION"
    return reply


def _structured_main(mode, source_write_error):
    import msvcrt

    if sys.stdin is None or sys.stdout is None:
        return 129
    try:
        msvcrt.setmode(0, os.O_BINARY)
        msvcrt.setmode(1, os.O_BINARY)
    except OSError:
        return 129
    try:
        payload = _read_request(sys.stdin.buffer)
    except ValueError:
        return 125
    except OSError:
        return 130
    out = sys.stdout.buffer
    out.write(b"ASC1")
    out.flush()
    if mode == "structured-wait":
        import time
        time.sleep(10)
        return 126
    if mode == "structured-flood":
        for _ in range(17):
            out.write(b"X" * 4096)
            out.flush()
        # Remain an active process for the supervisor's stop-and-reap check
        # even if all over-limit bytes fit in an enlarged kernel pipe buffer.
        import time
        time.sleep(10)
        return 126
    marker = os.environ.get("ASC_MARKER")
    port_text = os.environ.get("ASC_PORT", "")
    if (not marker or not port_text.isascii() or not port_text.isdecimal()
            or len(port_text) > 5 or not 0 < int(port_text) <= 65535):
        return 127
    marker_error = _file_access(marker, 0x80000000)  # GENERIC_READ
    outcome, native_error, tcp_source, tcp_phase = _loopback(int(port_text), bind_local=mode == "structured-network")
    controls = {"source_write_winerror": source_write_error, "marker_read_winerror": marker_error,
                "network_outcome": outcome, "network_winerror": native_error}
    if mode == "structured-network":
        udp_port = os.environ.get("ASC_UDP_PORT", "")
        if not udp_port.isascii() or not udp_port.isdecimal() or len(udp_port) > 5 or not 0 < int(udp_port) <= 65535:
            return 127
        controls["tcp_source_port"] = tcp_source
        controls["tcp_phase"] = tcp_phase
        controls["udp_probe"] = _udp_loopback(int(udp_port))
        controls["netiso_probe"] = _netiso_probe()
    response = json.dumps(_structured_reply(payload, controls), sort_keys=True, separators=(",", ":")).encode("ascii")
    if len(response) > 4092:
        return 128
    out.write(len(response).to_bytes(4, "little") + response)
    out.flush()
    return 0


def main():
    """Admit only a pinned, read-only, isolated Windows runtime and a fixed mode."""
    modes = ("structured", "structured-wait", "structured-flood", "structured-network")
    if (sys.platform != "win32" or len(sys.argv) != 2 or sys.argv[1] not in (*_CASES, *modes)
            or sys.version_info[:3] != (3, 14, 10) or sys.maxsize != 2**63 - 1
            or not all((sys.flags.isolated, sys.flags.no_site, sys.flags.dont_write_bytecode))):
        return 121
    root = Path(sys.executable).resolve().parent
    if (Path(__file__).resolve() != root / "asc" / "dev_windows_python_child.py"
            or {Path(path).resolve() for path in sys.path} != {root, root / "Lib"}):
        return 122
    # Request write access without changing the staged source.
    source_error = _file_access(__file__, 0x40000000)
    if source_error != 5:
        return 124 if source_error == 0 else 123
    if sys.argv[1] in modes:
        return _structured_main(sys.argv[1], source_error)
    return _scalar_frame(compute_trusted(fixed_request(sys.argv[1])))


if __name__ == "__main__":
    raise SystemExit(main())
