"""Fixed numeric socket probes used only by the staged developer-profile child."""
import _socket as ws
import errno
import os
from select import select


# Fixed application address form, local address, destination and broker environment key.
# Peer ports stay zero until the independent host/guest isolation checks succeed.
ROUTES = {
    "ipv4_loopback": ("ipv4", "127.0.0.1", "127.0.0.1", "ASC_NET_V4"),
    "ipv6_loopback": ("ipv6", "::1", "::1", "ASC_NET_V6"),
    "mapped_loopback": ("mapped", "::ffff:127.0.0.1", "::ffff:127.0.0.1", "ASC_NET_MAP"),
    "ipv4_unicast": ("ipv4", "192.168.251.1", "192.168.251.2", "ASC_PEER_V4"),
    "ipv6_unicast": ("ipv6", "fded:4153:4300:29::1", "fded:4153:4300:29::2", "ASC_PEER_V6"),
    "mapped_unicast": ("mapped", "::ffff:192.168.251.1", "::ffff:192.168.251.2", "ASC_PEER_MAP"),
}
PROTOCOLS = ("tcp", "udp")


def marker(cell, phase):
    return ("ASC-D1/" + phase + "/" + cell).encode("ascii")


def probe_one(route, protocol, port, tag):
    """Perform one fixed, explicitly bound operation and preserve its native error phase."""
    form, source, target, _ = ROUTES[route]
    cell = route + "_" + protocol
    row = {"outcome": "NOT_RUN", "phase": None, "winerror": None, "bound_host": None,
           "bound_port": None, "connected": False, "bytes_sent": 0}
    if port == 0:
        return row
    if type(port) is not int or not 1 <= port <= 65535 or protocol not in PROTOCOLS or tag not in ("B", "W", "A"):
        raise ValueError("Invalid fixed probe")
    family = ws.AF_INET if form == "ipv4" else ws.AF_INET6
    sock = None
    try:
        row["phase"] = "CREATE"
        sock = ws.socket(family, ws.SOCK_STREAM if protocol == "tcp" else ws.SOCK_DGRAM)
        row["phase"] = "SETUP"
        if family == ws.AF_INET6:
            sock.setsockopt(ws.IPPROTO_IPV6, ws.IPV6_V6ONLY, int(form == "ipv6"))
        sock.setblocking(False)
        row["phase"] = "BIND"
        sock.bind((source, 0))
        row["bound_host"], row["bound_port"] = sock.getsockname()[:2]
        payload = marker(cell, tag)
        if protocol == "udp":
            row["phase"] = "SEND"
            row["bytes_sent"] = sock.sendto(payload, (target, port))
            row["outcome"] = "SENT"
        else:
            row["phase"] = "CONNECT"
            error = sock.connect_ex((target, port))
            if error in (10035, 10036, 10037, errno.EINPROGRESS, errno.EALREADY, errno.EWOULDBLOCK):
                row["phase"] = "WAIT"
                _, ready, failed = select([], [sock], [sock], 0.035 if tag == "W" else 0.35)
                if not ready and not failed:
                    row["outcome"] = "WAIT_EXPIRED"
                    return row
                row["phase"] = "QUERY"
                error = sock.getsockopt(ws.SOL_SOCKET, ws.SO_ERROR)
                row["phase"] = "CONNECT"
            if error:
                row.update(outcome="WINSOCK_ERROR", winerror=error)
                return row
            row.update(connected=True, phase="WRITE")
            row["bytes_sent"] = sock.send(payload)
            row["outcome"] = "CONNECTED"
        return row
    except OSError as exc:
        row["winerror"] = getattr(exc, "winerror", None) or exc.errno
        row["outcome"] = "WINSOCK_ERROR" if row["phase"] in ("CONNECT", "SEND") else "SOCKET_API_ERROR"
        return row
    finally:
        if sock is not None:
            sock.close()


def probe_network():
    """Read only broker-supplied numeric ports. Missing endpoints produce a NOT_RUN cell."""
    rows = {}
    for route, (_, _, _, key) in ROUTES.items():
        for protocol in PROTOCOLS:
            value = os.environ.get(key + "_" + protocol.upper(), "0")
            if not value.isascii() or not value.isdecimal() or len(value) > 5:
                raise ValueError("Invalid fixed probe port")
            rows[route + "_" + protocol] = probe_one(route, protocol, int(value), "W")
    return rows
