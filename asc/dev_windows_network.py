"""Broker observations for one fixed TCP/UDP experiment on IPv4 loopback."""
import select
import socket

from .contracts import fields, require
from .dev_windows_wfp import observe_wfp_drop


_UDP_MESSAGE = b"ASC-UDP-1"
_UDP_CONTROL = b"ASC-UDP-CONTROL"


def _port(value):
    return type(value) is int and 1 <= value <= 65535


def validate_probe(control):
    """Validate the extended reply before trusting endpoint or capability evidence."""
    require(control["tcp_source_port"] is None or _port(control["tcp_source_port"]), "Invalid TCP source port")
    phase = control["tcp_phase"]
    outcome = control["network_outcome"]
    require((outcome in ("CONNECTED", "WINSOCK_ERROR") and phase == "CONNECT")
            or (outcome == "WAIT_EXPIRED" and phase == "WAIT")
            or (outcome == "SOCKET_API_ERROR" and phase in ("CREATE", "SETUP", "BIND", "WAIT", "QUERY")),
            "Invalid TCP action and outcome")
    require(phase not in ("CREATE", "SETUP", "BIND") or control["tcp_source_port"] is None,
            "TCP source port requires a completed bind")
    udp = control["udp_probe"]
    fields(udp, {"outcome", "winerror", "sent_bytes", "socket_phase", "source_port"})
    require(udp["source_port"] is None or _port(udp["source_port"]), "Invalid UDP source port")
    require(type(udp["sent_bytes"]) is int, "Invalid datagram byte count")
    if udp["outcome"] == "SENT":
        require(udp["socket_phase"] == "SEND" and udp["winerror"] is None
                and udp["sent_bytes"] == len(_UDP_MESSAGE), "Invalid successful datagram")
    else:
        require(udp["outcome"] == "WINSOCK_ERROR" and type(udp["winerror"]) is int and udp["winerror"] > 0
                and udp["sent_bytes"] == 0 and udp["socket_phase"] in ("CREATE", "SETUP", "BIND", "SEND")
                and (udp["socket_phase"] == "SEND" or udp["source_port"] is None), "Invalid UDP error")
    capability = control["netiso_probe"]
    fields(capability, {"status", "return_code", "netiso_error", "native_error"})
    rc, kind, native = (capability[key] for key in ("return_code", "netiso_error", "native_error"))
    if type(rc) is int and rc == 0:
        require(type(kind) is int and native is None, "Invalid capability diagnosis")
        expected = ("NO_MISSING_CAPABILITY" if kind == 0 else "MISSING_CAPABILITY" if kind in (1, 2, 3)
                    else "UNKNOWN_ENUM")
        require(capability["status"] == expected, "Mismatched capability diagnosis")
    else:
        require(capability["status"] == "UNAVAILABLE" and kind is None
                and (rc is None or type(rc) is int and 0 < rc <= 0xffffffff)
                and (native is None or rc is None and type(native) is int and native > 0),
                "Invalid unavailable capability diagnosis")


def tcp_observation(listener, source_port):
    """Match an accepted peer to the restricted worker's reported TCP endpoint."""
    if not select.select([listener], [], [], 0)[0]:
        return False
    peer, source = listener.accept()
    peer.close()
    return True if _port(source_port) and source == ("127.0.0.1", source_port) else None


def udp_positive(endpoint):
    """Verify a separately labeled datagram from an independent local sender."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        sender.bind(("127.0.0.1", 0))
        peer = sender.getsockname()
        if sender.sendto(_UDP_CONTROL, endpoint.getsockname()) != len(_UDP_CONTROL):
            return False
        if not select.select([endpoint], [], [], 0.25)[0]:
            return False
        data, source = endpoint.recvfrom(64)
        return data == _UDP_CONTROL and source == peer


def udp_observation(endpoint, source_port):
    """Compare one received datagram with the child payload and its bound source port."""
    if not select.select([endpoint], [], [], 0.05)[0]:
        return False
    data, source = endpoint.recvfrom(64)
    if data == _UDP_MESSAGE and _port(source_port) and source == ("127.0.0.1", source_port):
        return True
    return None  # An uncorrelated packet cannot support a delivery/denial claim.


def classify_flow(outcome, winerror, observed, positive_controls, not_exempt, wfp):
    """Classify one local flow. Timeouts, absent delivery and metadata alone stay open."""
    if observed is True or outcome == "CONNECTED":
        return "CONFIRMED_DELIVERY"
    if positive_controls is not True or not_exempt is not True or observed is not False:
        return "UNVERIFIED_CONTROL"
    if outcome == "WINSOCK_ERROR" and type(winerror) is int and winerror == 10013:
        return "WINSOCK_ACCESS_DENIED"
    eligible = ((outcome in ("WAIT_EXPIRED", "SENT") and winerror is None)
                or (outcome == "WINSOCK_ERROR" and type(winerror) is int and winerror == 10060))
    if eligible and type(wfp) is dict:
        kind = wfp.get("event_type")
        keys = ("package_sid_matched", "app_id_matched", "flow_time_matched", "loopback")
        if (set(wfp) == set(keys) | {"status", "event_type", "policy_modified", "native_error"}
                and kind in ("CLASSIFY_DROP", "CAPABILITY_DROP") and wfp.get("status") == "MATCHED"
                and all(wfp.get(key) is True for key in keys) and wfp.get("policy_modified") is False
                and "native_error" in wfp and wfp["native_error"] is None):
            return "WFP_" + kind
    return "HOLD_PENDING_EXPLICIT_DENIAL"


def measure(row, control, executable, sid, tcp_port, udp, *, audit_flows=False):
    """Correlate native evidence while the recorded stage and package still exist."""
    obs = row["observations"]
    probe = obs["network_probe"]
    if audit_flows:
        from .dev_windows_loopback_audit import observe_worker_flow_5157
        obs["audit_flows"] = {}
    udp_result = control["udp_probe"]
    probe["udp_received"] = udp_observation(udp, udp_result["source_port"])
    probe["udp_positive_after"] = udp_positive(udp)
    not_exempt = obs["loopback_policy"]["status"] == "NOT_EXEMPT"
    udp_outcome = udp_result["outcome"] if udp_result["socket_phase"] == "SEND" else "SOCKET_API_ERROR"
    for name, protocol, source, target, outcome, error, observed, positive in (
            ("tcp", 6, control["tcp_source_port"], tcp_port, control["network_outcome"], control["network_winerror"],
             obs["restricted_loopback_accepted"], obs["positive_before"] and obs["positive_after"]),
            ("udp", 17, udp_result["source_port"], udp.getsockname()[1], udp_outcome, udp_result["winerror"],
             probe["udp_received"], probe["udp_positive_before"] and probe["udp_positive_after"])):
        evidence = None
        attempted = (outcome in ("WAIT_EXPIRED", "SENT")
                     or outcome == "WINSOCK_ERROR" and type(error) is int and error in (10013, 10060))
        eligible = attempted and positive and not_exempt and observed is False and _port(source)
        if eligible:
            evidence = observe_wfp_drop(executable, sid, protocol, source, target,
                                        obs["resume_utc_ns"], obs["reaped_utc_ns"])
        probe[name + "_wfp"] = evidence
        probe[name] = classify_flow(outcome, error, observed, positive, not_exempt, evidence)
        if audit_flows:
            pid, start, end = row["usage"]["worker_pid"], obs["resume_utc_ns"], obs["reaped_utc_ns"]
            query = {"pid": pid, "protocol": protocol, "source_port": source, "dest_port": target,
                     "start_utc_ns": start, "end_utc_ns": end}
            event = observe_worker_flow_5157(pid, protocol, source, target, executable, start, end) if eligible else None
            obs["audit_flows"][name] = {"query": query, "event": event}
