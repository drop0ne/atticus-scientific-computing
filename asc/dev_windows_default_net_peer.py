"""One fixed offline Hyper-V peer service. The host owns the isolated experiment."""
from contextlib import ExitStack, closing
import hashlib
import ipaddress
import json
from pathlib import Path
import select
import socket
import sys

from .dev_windows_default_net_child import PROTOCOLS, ROUTES, marker


SERVICE_ID = "29c80de8-6cc9-4c26-9052-eb2bba9cb7ab"
PEER_SCOPE = "ASC_DEFAULT_PROFILE_ISOLATED_PEER_V1"
MAX_MESSAGE = 8192
ARITHMETIC_SESSIONS = 8  # Seven reviewed requests and one request at the byte limit.
PEER_CELLS = tuple(route + "_" + p for route in ROUTES if route.endswith("unicast") for p in PROTOCOLS)


def code_digest():
    """Bind the reviewed service and its marker/address table to this checkout."""
    digest = hashlib.sha256()
    for name in ("dev_windows_default_net_child.py", "dev_windows_default_net_peer.py",
                 "dev_windows_peer_topology.py", "dev_windows_peer_topology.ps1"):
        digest.update(hashlib.sha256(Path(__file__).with_name(name).read_bytes()).digest())
    return digest.hexdigest()


def exact_ip(address):
    value = ipaddress.ip_address(address)
    return str(value.ipv4_mapped or value) if value.version == 6 else str(value)


def listen(stack, route, protocol):
    form, _, destination, _ = ROUTES[route]
    family = socket.AF_INET6 if form == "ipv6" else socket.AF_INET
    kind = socket.SOCK_STREAM if protocol == "tcp" else socket.SOCK_DGRAM
    receiver = stack.enter_context(closing(socket.socket(family, kind)))
    if family == socket.AF_INET6:
        receiver.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    if sys.platform == "win32":
        receiver.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    receiver.bind((exact_ip(destination), 0))
    if protocol == "tcp":
        receiver.listen(3)
    return receiver


def receive(receiver, cell, source_port, phase):
    """Observe at most one same-flow marker. Return no unrelated source or payload."""
    row = {"state": "UNAVAILABLE", "source_matched": False, "marker_matched": False}
    if receiver is None:
        return row
    route, protocol = cell.rsplit("_", 1)
    expected = marker(cell, phase)
    source = exact_ip(ROUTES[route][1])
    try:
        if not select.select([receiver], [], [], 0.075 if phase == "W" else 0.3)[0]:
            return row | {"state": "ABSENT"}
        if protocol == "tcp":
            stream, address = receiver.accept()
            with stream:
                row["source_matched"] = exact_ip(address[0]) == source and address[1] == source_port
                if row["source_matched"]:
                    stream.settimeout(0.25)
                    data = b""
                    while len(data) < len(expected):
                        chunk = stream.recv(len(expected) - len(data))
                        if not chunk:
                            break
                        data += chunk
                    row["marker_matched"] = data == expected
        else:
            data, address = receiver.recvfrom(128)
            row["source_matched"] = exact_ip(address[0]) == source and address[1] == source_port
            row["marker_matched"] = data == expected
        row["state"] = "MATCHED" if row["source_matched"] and row["marker_matched"] else "AMBIGUOUS"
    except (OSError, ValueError):
        # An accepted TCP peer can establish delivery even when the marker read failed.
        row["state"] = "AMBIGUOUS" if row["source_matched"] else "UNAVAILABLE"
    return row


def send_message(stream, payload):
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("ascii")
    if not 0 < len(body) <= MAX_MESSAGE:
        raise ValueError("Invalid peer frame length")
    stream.sendall(len(body).to_bytes(4, "little") + body)


def read_message(stream):
    def unique(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate peer field")
            result[key] = value
        return result
    def exact(size):
        data = bytearray()
        while len(data) < size:
            part = stream.recv(size - len(data))
            if not part:
                raise EOFError("Incomplete peer frame")
            data.extend(part)
        return bytes(data)
    size = int.from_bytes(exact(4), "little")
    if not 0 < size <= MAX_MESSAGE:
        raise ValueError("Invalid peer frame length")
    return json.loads(exact(size).decode("ascii"), object_pairs_hook=unique)


def serve(stream, topology):
    """Three ordered observations; the only allowed inputs are phase and six source ports."""
    if topology.get("status") != "PASS":
        send_message(stream, {"scope": PEER_SCOPE, "status": "UNAVAILABLE"})
        return
    with ExitStack() as owned:
        endpoints = {cell: listen(owned, *cell.rsplit("_", 1)) for cell in PEER_CELLS}
        ports = {cell: endpoint.getsockname()[1] for cell, endpoint in endpoints.items()}
        send_message(stream, {"scope": PEER_SCOPE, "status": "PASS", "code_sha256": code_digest(),
                              "checks": topology["checks"], "ports": ports})
        for phase in ("B", "W", "A"):
            command = read_message(stream)
            if type(command) is not dict or set(command) != {"phase", "source_ports"} or command["phase"] != phase:
                raise ValueError("Incorrect peer observation phase")
            ports = command["source_ports"]
            if (type(ports) is not dict or set(ports) != set(PEER_CELLS) or
                    any(p is not None and (type(p) is not int or not 1 <= p <= 65535) for p in ports.values())):
                raise ValueError("Incorrect source-port record")
            send_message(stream, {cell: receive(endpoints[cell], cell, ports[cell], phase) for cell in PEER_CELLS})
    send_message(stream, {"listeners_closed": all(endpoint.fileno() == -1 for endpoint in endpoints.values())})


def main():
    """Bind only to the parent hypervisor on the independently verified offline guest."""
    if sys.platform != "win32" or sys.version_info[:3] != (3, 14, 10) or len(sys.argv) != 1:
        raise SystemExit("This fixture requires the pinned offline Windows guest")
    from .dev_windows_peer_topology import observe_guest_topology
    topology = observe_guest_topology()
    if topology.get("status") != "PASS":
        raise SystemExit("Isolated guest topology unavailable")
    with socket.socket(socket.AF_HYPERV, socket.SOCK_STREAM, socket.HV_PROTOCOL_RAW) as listener:
        listener.bind((socket.HV_GUID_PARENT, SERVICE_ID))
        listener.listen(1)
        listener.settimeout(120)
        for _ in range(ARITHMETIC_SESSIONS):
            stream, _ = listener.accept()
            with stream:
                stream.settimeout(90)
                try:
                    serve(stream, observe_guest_topology())
                except (EOFError, OSError, ValueError):
                    # A failed worker still consumes its slot. Its fresh listeners
                    # close before the next independent worker can connect.
                    continue


if __name__ == "__main__":
    main()
