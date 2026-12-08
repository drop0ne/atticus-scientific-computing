"""Closed developer-profile child. Accept a single framed, reviewed scalar request."""
import json
import os
from pathlib import Path
import sys
import time

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError, compute_trusted
from asc.dev_windows_python_child import _read_request


def main():
    boundaries = ("structured-default-at-limit", "structured-default-over-limit")
    modes = {"structured-default", "structured-default-wait", "structured-default-flood", "structured-default-memory", *boundaries}
    if (sys.platform != "win32" or sys.version_info[:3] != (3, 14, 10) or sys.maxsize != 2**63 - 1
            or len(sys.argv) != 2 or sys.argv[1] not in modes
            or not all((sys.flags.isolated, sys.flags.no_site, sys.flags.dont_write_bytecode))):
        return 121
    root = Path(sys.executable).resolve().parent
    if (Path(__file__).resolve() != root / "asc" / "dev_windows_default_child.py"
            or {Path(p).resolve() for p in sys.path} != {root, root / "Lib"}):
        return 122
    import msvcrt
    from _sha2 import sha256

    if sys.stdin is None or sys.stdout is None:
        return 129
    msvcrt.setmode(0, os.O_BINARY)
    msvcrt.setmode(1, os.O_BINARY)
    mode = sys.argv[1]
    if mode in boundaries:
        # All previous startup diagnostics are ahead of this marker in the
        # very same pipe. The broker budgets the actual remaining bytes.
        msvcrt.setmode(2, os.O_BINARY)
        sys.stderr.buffer.write(b"ASC:OUTPUT-BUDGET\n")
        sys.stderr.buffer.flush()
        control = sys.stdin.buffer.read(4)
        stdout_budget = int.from_bytes(control, "little")
        if len(control) != 4 or not 36 <= stdout_budget <= 65537:
            return 127
    try:
        payload = _read_request(sys.stdin.buffer)
    except ValueError:
        return 125
    out = sys.stdout.buffer
    out.write(b"ASC1")
    out.flush()
    if mode in boundaries:
        out.write(sha256(payload).digest() + b"X" * (stdout_budget - 36))
        out.flush()
        if mode == "structured-default-over-limit":
            time.sleep(10)
            return 126
        return 0
    if mode == "structured-default-memory":
        try:
            bytearray(134217728)
        except MemoryError:
            return 133
        return 134
    if mode in ("structured-default-wait", "structured-default-flood"):
        if mode == "structured-default-flood":
            for _ in range(17):
                out.write(b"X" * 4096)
                out.flush()
        time.sleep(10)
        return 126
    from asc.dev_windows_default_fs_child import probe_filesystem
    from asc.dev_windows_default_net_child import probe_network
    # Raw observations travel with the exact arithmetic response. The broker
    # evaluates them against evidence obtained outside this process.
    reply = {"code": None, "output": None, "request_sha256": sha256(payload).hexdigest(),
             "controls": {"filesystem": probe_filesystem(), "network": probe_network()}}
    try:
        reply["output"] = compute_trusted(payload)
    except OutputLimitError:
        reply["code"] = "OUTPUT_LIMIT_EXCEEDED"
    except ContractError:
        reply["code"] = "INVALID_OPERATION"
    encoded = json.dumps(reply, separators=(",", ":"), sort_keys=True).encode("ascii")
    if not 0 < len(encoded) <= 16384:
        return 128
    out.write(len(encoded).to_bytes(4, "little") + encoded)
    out.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
