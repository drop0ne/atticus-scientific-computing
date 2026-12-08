"""Read local Windows routing and Hyper-V facts for the fixed offline peer fixture.

The host VM identifier is a local AF_HYPERV address. Use public_topology()
for a portable receipt. The guest has its own mandatory route/adapter check.
No query sends a packet, starts a VM, or changes a route or network service.
"""
import ctypes
import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID


HOST_IPV4, PEER_IPV4 = "192.168.251.1", "192.168.251.2"
HOST_IPV6, PEER_IPV6 = "fded:4153:4300:29::1", "fded:4153:4300:29::2"
_SCRIPT = Path(__file__).with_suffix(".ps1")
_HOST_CHECKS = {"hyperv_available", "single_internal_switch", "known_guest_running",
                "exclusive_switch_members", "host_vnic_matches_switch"}
_NETWORK_CHECKS = {"single_up_adapter", "known_loopback_interface", "only_fixture_interfaces_connected",
                   "forwarding_disabled", "fixed_source_addresses", "only_fixture_addresses",
                   "no_default_route", "only_local_routes", "direct_v4_peer_route",
                   "direct_v6_peer_route", "no_nat", "no_sharing_or_routing_service", "no_network_bridge"}
_REASONS = {"PASS": "VERIFIED_LOCAL_TOPOLOGY", "NOT_RUN": "FIXTURE_REQUIREMENT_UNMET",
            "UNKNOWN": "NATIVE_QUERY_UNAVAILABLE"}


def _unavailable(status, reason):
    return {"status": status, "reason": reason, "checks": {}, "vm_id": None}


def _decode(raw, side):
    if len(raw) > 4096:
        raise ValueError("Oversized topology receipt")
    row = json.loads(raw.decode("utf-8-sig"))
    if type(row) is not dict or set(row) != {"status", "reason", "checks", "vm_id"}:
        raise ValueError("Unexpected topology receipt")
    status = row["status"]
    checks = row["checks"]
    required = _NETWORK_CHECKS | (_HOST_CHECKS if side == "Host" else set())
    if (type(status) is not str or status not in _REASONS or row["reason"] != _REASONS[status]
            or type(checks) is not dict or not checks.keys() <= required
            or any(type(value) is not bool for value in checks.values())):
        raise ValueError("Invalid topology observations")
    if status == "PASS" and (set(checks) != required or not all(checks.values())):
        raise ValueError("Incomplete topology evidence")
    if status == "NOT_RUN" and False not in checks.values():
        raise ValueError("Missing failed prerequisite")
    if status == "PASS" and side == "Host":
        identifier = row["vm_id"]
        if not isinstance(identifier, str) or str(UUID(identifier)) != identifier or not UUID(identifier).int:
            raise ValueError("Invalid local VM identity")
    elif row["vm_id"] is not None:
        raise ValueError("Unexpected VM identity")
    return row


def _windows_powershell():
    # Resolve the OS installation itself rather than PATH or a caller-selected executable.
    fn = ctypes.WinDLL("kernel32", winmode=0x800).GetSystemDirectoryW
    fn.argtypes, fn.restype = [ctypes.c_wchar_p, ctypes.c_uint32], ctypes.c_uint32
    result = ctypes.create_unicode_buffer(32768)
    if not 0 < fn(result, len(result)) < len(result):
        raise OSError("System directory unavailable")
    return Path(result.value) / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def _observe(side):
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        return _unavailable("NOT_RUN", "WINDOWS_X64_REQUIRED")
    try:
        command = [str(_windows_powershell()), "-NoLogo", "-NoProfile", "-NonInteractive",
                   "-File", str(_SCRIPT), "-Side", side]
        completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, timeout=20, check=False)
        if completed.returncode == 0:
            return _decode(completed.stdout, side)
    except subprocess.TimeoutExpired:
        return _unavailable("UNKNOWN", "NATIVE_QUERY_TIMEOUT")
    except (OSError, ValueError, TypeError):
        pass
    return _unavailable("UNKNOWN", "NATIVE_QUERY_UNAVAILABLE")


def observe_peer_topology():
    """Inspect the host, including the sole switch member VM, without any guest connection."""
    return _observe("Host")


def observe_guest_topology():
    """Inspect the peer guest itself before opening its local control listener."""
    return _observe("Guest")


def public_topology(observation):
    """Project a native observation to publishable local facts, omitting the control address."""
    return {key: observation[key] for key in ("status", "reason", "checks")}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--side", choices=("host", "guest"), required=True)
    args = parser.parse_args()
    observe = observe_peer_topology if args.side == "host" else observe_guest_topology
    print(json.dumps(public_topology(observe()), sort_keys=True))
