"""Isolated process entries for the fixed guardian and its deliberately terminated test supervisor."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from asc.contracts import MAX_REQUEST_BYTES
    from asc.dev_windows_control_filter import hosted_default_network_allowed
    from asc.dev_windows_default_lifecycle import Guardian, _api, _launch_guardian, _send

    if not hosted_default_network_allowed():
        raise SystemExit(2)
    if sys.argv[1:] == ["crash-supervisor"]:
        from asc.dev_windows_transport import transport_request
        raise SystemExit(_launch_guardian(transport_request("add"), "wait", None, forwarding=True))
    if len(sys.argv) != 5 or sys.argv[1] != "guardian":
        raise SystemExit(2)
    from asc.dev_windows_default_worker import _run_guarded_default
    supervisor, cancellation = (int(arg) for arg in sys.argv[2:4])
    api = _api()
    try:
        guardian = Guardian(api, supervisor, cancellation, _send)
        if not guardian.supervisor_alive():
            raise SystemExit(2)
        payload = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
        if not 0 < len(payload) <= MAX_REQUEST_BYTES:
            raise SystemExit(2)
        row = _run_guarded_default(payload, sys.argv[4], guardian)
        _send({"event": "RESULT", "row": guardian.finish(row)})
    finally:
        api.CloseHandle(cancellation)
        api.CloseHandle(supervisor)
