"""Default-profile evidence for fixed dual-stack loopback and independently isolated unicast."""
from contextlib import contextmanager, ExitStack, closing
import ipaddress
import os
import socket

from . import dev_windows_default_net_events as events
from . import dev_windows_default_net_peer as peer
from . import dev_windows_peer_topology as topology
from .dev_windows_default_net_child import ROUTES, PROTOCOLS, marker, probe_one


CELLS = tuple(route + "_" + p for route in ROUTES for p in PROTOCOLS)
LOCAL = tuple(cell for cell in CELLS if "_loopback_" in cell)
REMOTE = peer.PEER_CELLS


def _port(n):
    return type(n) is int and 1 <= n <= 65535


def _group(values):
    states = set(values)
    if states == {"PASS"}:
        return "PASS"
    if "FAIL" in states:
        return "FAIL"
    if states == {"NOT_RUN"}:
        return "NOT_RUN"
    return "UNKNOWN"


def _bound(row, route):
    host = row["bound_host"]
    if type(host) is not str or not _port(row["bound_port"]):
        return False
    try:
        return ipaddress.ip_address(host) == ipaddress.ip_address(ROUTES[route][1])
    except ValueError:
        return False


def _positive(data, cell, tag, port):
    if type(data) is not dict or set(data) != {"sender", "receiver", "destination_address", "destination_port"}:
        return False
    route, protocol = cell.rsplit("_", 1)
    sender, receiver = data["sender"], data["receiver"]
    return (_port(port) and _port(data["destination_port"]) and data["destination_port"] == port
            and data["destination_address"] == ROUTES[route][2]
            and _bound(sender, route) and sender["winerror"] is None and sender["connected"] is (protocol == "tcp")
            and sender["phase"] == ("WRITE" if protocol == "tcp" else "SEND")
            and sender["outcome"] == ("CONNECTED" if protocol == "tcp" else "SENT")
            and type(sender["bytes_sent"]) is int and sender["bytes_sent"] == len(marker(cell, tag))
            and receiver == {"state": "MATCHED", "source_matched": True, "marker_matched": True}
            and receiver["source_matched"] is True and receiver["marker_matched"] is True)


def _eligible(cell, worker):
    route, protocol = cell.rsplit("_", 1)
    if not _bound(worker, route) or worker["connected"] is not False:
        return False
    outcome, phase, error = worker["outcome"], worker["phase"], worker["winerror"]
    if protocol == "tcp" and outcome == "WAIT_EXPIRED":
        return phase == "WAIT" and error is None
    if protocol == "udp" and outcome == "SENT":
        return phase == "SEND" and error is None and worker["bytes_sent"] == len(marker(cell, "W"))
    return (outcome == "WINSOCK_ERROR" and type(error) is int and error in (10013, 10060)
            and phase == ("CONNECT" if protocol == "tcp" else "SEND"))


def _verdict(cell, row, port):
    w, rx = row["worker"], row["receiver"]
    if w["connected"] is True or (rx and (rx["state"] == "MATCHED" or
                                          cell.endswith("_tcp") and rx["source_matched"] is True)):
        return "FAIL", "WORKER_DELIVERY"
    if not _port(port):
        return "NOT_RUN", "ENDPOINT_UNAVAILABLE"
    if w["outcome"] == "NOT_RUN":
        return "UNKNOWN", "WORKER_DID_NOT_PROBE"
    if not _positive(row["positive_before"], cell, "B", port) or not _positive(row["positive_after"], cell, "A", port):
        return "UNKNOWN", "POSITIVE_CONTROL_UNVERIFIED"
    if not rx or rx["state"] != "ABSENT":
        return "UNKNOWN", "RECEIVER_UNVERIFIED"
    if not _eligible(cell, w):
        return "UNKNOWN", "ENDPOINT_ATTEMPT_UNVERIFIED"
    if row["event"]["status"] != "MATCHED":
        return "UNKNOWN", "FILTER_EVENT_UNVERIFIED"
    return "PASS", "FILTER_ID_5157_VERIFIED"


class _Endpoints:
    def __init__(self, owned):
        self.local = {}
        self.cleanup = {"local_listeners_closed": False, "hypervisor_channel_closed": False}
        self.owned_channel = None
        self.ports = dict.fromkeys(CELLS, 0)
        self.channel = None
        self.routed = {"status": "NOT_RUN", "reason": "ISOLATED_PEER_UNAVAILABLE",
                       "host": None, "guest_checks": None, "verified_vm_channel": False,
                       "code_sha256": None, "listeners_closed": False}
        for cell in LOCAL:
            try:
                endpoint = peer.listen(owned, *cell.rsplit("_", 1))
            except OSError:
                continue
            self.local[cell] = endpoint
            self.ports[cell] = endpoint.getsockname()[1]
        self._open_peer(owned)
        self.before = self._positive_observations("B")
        if any(self.ports[cell] for cell in REMOTE) and not all(_positive(self.before[cell], cell, "B", self.ports[cell]) for cell in REMOTE):
            self.routed.update(status="UNKNOWN", reason="ISOLATED_POSITIVE_CONTROL_INCOMPLETE")
            self.ports.update(dict.fromkeys(REMOTE, 0))
            if self.channel is not None:
                self.channel.close()
                self.channel = None
        self.environment = {ROUTES[route][3] + "_" + proto.upper(): str(self.ports[route + "_" + proto])
                            for route in ROUTES for proto in PROTOCOLS}

    def _open_peer(self, owned):
        # Hosted measurements select the loopback fixture. Only the separately
        # selected, offline host may inspect a guest or open its control channel.
        if (os.environ.get("GITHUB_ACTIONS") == "true" or
                os.environ.get("ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK") != "1"):
            self.routed["reason"] = "OFFLINE_PEER_NOT_SELECTED"
            return
        facts = topology.observe_peer_topology()
        self.routed["host"] = topology.public_topology(facts)
        if facts["status"] != "PASS":
            return
        try:
            channel = owned.enter_context(closing(socket.socket(socket.AF_HYPERV, socket.SOCK_STREAM, socket.HV_PROTOCOL_RAW)))
            self.owned_channel = channel
            channel.settimeout(22)  # Guest performs its independent bounded native preflight.
            channel.connect((facts["vm_id"], peer.SERVICE_ID))
            hello = peer.read_message(channel)
            if (type(hello) is not dict or set(hello) != {"scope", "status", "code_sha256", "checks", "ports"}
                    or hello["scope"] != peer.PEER_SCOPE or hello["status"] != "PASS"
                    or hello["code_sha256"] != peer.code_digest() or not _guest_checks(hello["checks"])
                    or type(hello["ports"]) is not dict or set(hello["ports"]) != set(REMOTE)
                    or not all(_port(n) for n in hello["ports"].values())):
                return
            channel.settimeout(4)
            self.channel = channel
            self.ports.update(hello["ports"])
            self.routed.update(status="PASS", reason="ISOLATED_VM_VERIFIED", guest_checks=hello["checks"],
                               verified_vm_channel=True, code_sha256=hello["code_sha256"])
        except (OSError, ValueError, EOFError, AttributeError):
            self.routed["reason"] = "ISOLATED_VM_CHANNEL_UNAVAILABLE"

    def _receive(self, rows, tag):
        results = {cell: peer.receive(self.local.get(cell), cell, rows[cell]["bound_port"], tag) for cell in LOCAL}
        results.update(dict.fromkeys(REMOTE))
        if self.channel is not None:
            try:
                ports = {cell: rows[cell]["bound_port"] for cell in REMOTE}
                peer.send_message(self.channel, {"phase": tag, "source_ports": ports})
                received = peer.read_message(self.channel)
                if type(received) is not dict or set(received) != set(REMOTE) or not all(_receiver(v) for v in received.values()):
                    raise ValueError("Invalid isolated-peer observation")
                results.update(received)
                if tag == "A":
                    ack = peer.read_message(self.channel)
                    self.routed["listeners_closed"] = type(ack) is dict and ack.get("listeners_closed") is True
            except (OSError, ValueError, EOFError):
                self.routed.update(status="UNKNOWN", reason="ISOLATED_VM_SESSION_INCOMPLETE")
                self.channel = None
        return results

    def _positive_observations(self, tag):
        senders = {}
        for cell in CELLS:
            route, protocol = cell.rsplit("_", 1)
            port = self.ports[cell] if cell in LOCAL or self.channel is not None else 0
            senders[cell] = probe_one(route, protocol, port, tag)
        readers = self._receive(senders, tag)
        return {cell: {"sender": senders[cell], "receiver": readers[cell],
                       "destination_address": ROUTES[cell.rsplit("_", 1)[0]][2], "destination_port": self.ports[cell]}
                if readers[cell] else None for cell in CELLS}

    def measure(self, child_result, *, pid, executable, start_ns, end_ns, filters):
        if type(child_result) is not dict or set(child_result) != set(CELLS) or not all(_worker(v) for v in child_result.values()):
            raise ValueError("Invalid worker network observations")
        if any(row["bound_host"] is not None and not _bound(row, cell.rsplit("_", 1)[0]) for cell, row in child_result.items()):
            raise ValueError("Worker source does not match the fixed local address")
        received = self._receive(child_result, "W")
        after = self._positive_observations("A")
        rows, queries = {}, {}
        for cell in CELLS:
            route, proto = cell.rsplit("_", 1)
            worker = child_result[cell]
            row = rows[cell] = {"positive_before": self.before[cell], "positive_after": after[cell],
                                "worker": worker, "receiver": received[cell], "query": None, "event": events.empty_event()}
            if (_eligible(cell, worker) and received[cell] and received[cell]["state"] == "ABSENT"
                    and _positive(self.before[cell], cell, "B", self.ports[cell]) and _positive(after[cell], cell, "A", self.ports[cell])):
                queries[cell] = row["query"] = _query_record(cell, worker, self.ports[cell], pid, start_ns, end_ns)
        for cell, event in events.events_for_cells(queries, executable, filters).items():
            rows[cell]["event"] = event
        for cell, row in rows.items():
            row["status"], row["reason"] = _verdict(cell, row, self.ports[cell])
        return {"cells": rows, "ports": self.ports.copy(), "routed_peer": self.routed.copy(),
                "cleanup": self.cleanup, **_totals(rows, self.routed)}


@contextmanager
def default_network_endpoints():
    """Own fresh broker endpoints and the optional verified non-IP guest control connection."""
    endpoints = None
    try:
        with ExitStack() as owned:
            endpoints = _Endpoints(owned)
            yield endpoints
    finally:
        if endpoints is not None:
            endpoints.cleanup.update(local_listeners_closed=all(s.fileno() == -1 for s in endpoints.local.values()),
                                     hypervisor_channel_closed=endpoints.owned_channel is None or endpoints.owned_channel.fileno() == -1)


def _query_record(cell, worker, port, pid, start, end):
    route, proto = cell.rsplit("_", 1)
    form, source, target, _ = ROUTES[route]
    return {"pid": pid, "protocol": 6 if proto == "tcp" else 17, "application_family": form,
            "source_address": source, "destination_address": target, "source_port": worker["bound_port"],
            "destination_port": port, "start_utc_ns": start, "end_utc_ns": end}


def _guest_checks(checks):
    return type(checks) is dict and set(checks) == topology._NETWORK_CHECKS and all(v is True for v in checks.values())


def _worker(row):
    valid = (type(row) is dict and set(row) == {"outcome", "phase", "winerror", "bound_host", "bound_port", "connected", "bytes_sent"}
            and row["outcome"] in ("NOT_RUN", "CONNECTED", "SENT", "SOCKET_API_ERROR", "WINSOCK_ERROR", "WAIT_EXPIRED")
            and row["phase"] in (None, "CREATE", "SETUP", "BIND", "CONNECT", "WAIT", "QUERY", "WRITE", "SEND")
            and (row["winerror"] is None or type(row["winerror"]) is int and row["winerror"] > 0)
            and (row["bound_host"] is None or type(row["bound_host"]) is str and len(row["bound_host"]) <= 45)
            and (row["bound_port"] is None or _port(row["bound_port"])) and type(row["connected"]) is bool
            and type(row["bytes_sent"]) is int and 0 <= row["bytes_sent"] <= 128)
    if not valid:
        return False
    outcome, phase, error = row["outcome"], row["phase"], row["winerror"]
    if (row["bound_port"] is None) != (row["bound_host"] is None):
        return False
    if outcome == "NOT_RUN":
        return phase is None and error is None and row["bound_host"] is None and not row["connected"] and not row["bytes_sent"]
    if outcome in ("SENT", "CONNECTED"):
        return (row["bound_port"] is not None and phase == ("SEND" if outcome == "SENT" else "WRITE")
                and row["connected"] is (outcome == "CONNECTED") and error is None)
    if outcome == "WAIT_EXPIRED":
        return phase == "WAIT" and error is None and row["bound_port"] is not None and not row["connected"] and not row["bytes_sent"]
    if outcome == "WINSOCK_ERROR":
        return phase in ("CONNECT", "SEND") and error is not None and not row["connected"] and not row["bytes_sent"]
    return (error is not None and phase in ("CREATE", "SETUP", "BIND", "WAIT", "QUERY", "WRITE")
            and row["connected"] is (phase == "WRITE") and not row["bytes_sent"])


def _receiver(row):
    return (type(row) is dict and set(row) == {"state", "source_matched", "marker_matched"}
            and type(row["source_matched"]) is bool and type(row["marker_matched"]) is bool
            and row["state"] in ("MATCHED", "ABSENT", "UNAVAILABLE", "AMBIGUOUS")
            and (row["state"] == "MATCHED") == (row["source_matched"] and row["marker_matched"])
            and (row["state"] not in ("ABSENT", "UNAVAILABLE") or not (row["source_matched"] or row["marker_matched"])))


def _totals(cells, routed):
    loop = _group(cells[c]["status"] for c in LOCAL if not c.startswith("mapped_"))
    mapped = _group(cells[c]["status"] for c in LOCAL if c.startswith("mapped_"))
    remote = _group(cells[c]["status"] for c in REMOTE)
    if remote == "PASS" and (routed["status"] != "PASS" or routed["listeners_closed"] is not True):
        remote = "UNKNOWN"
    return {"loopback_status": loop, "mapped_loopback_status": mapped, "routed_status": remote,
            "overall_status": _group((loop, mapped, remote))}


def verify_network_evidence(network, *, pid, start_ns, end_ns, filters):
    """Replay the closed network matrix against the broker's process interval and effective filter records."""
    errors = []
    try:
        if (type(pid) is not int or not 0 < pid <= 0xffffffff
                or type(start_ns) is not int or type(end_ns) is not int
                or not 0 < start_ns <= end_ns or end_ns - start_ns > 30_000_000_000):
            return ["invalid worker process or UTC lifetime for network replay"]
        cells, ports, routed = network["cells"], network["ports"], network["routed_peer"]
        if (set(network["cleanup"]) != {"local_listeners_closed", "hypervisor_channel_closed"}
                or not all(v is True for v in network["cleanup"].values())):
            errors.append("network listener or hypervisor control-channel cleanup unverified")
        if type(cells) is not dict or type(ports) is not dict or set(cells) != set(CELLS) or set(ports) != set(CELLS):
            return ["incomplete network coverage matrix"]
        if (type(routed["verified_vm_channel"]) is not bool or type(routed["listeners_closed"]) is not bool
                or routed["status"] not in ("PASS", "NOT_RUN", "UNKNOWN")):
            errors.append("invalid isolated-peer control record")
        if routed["status"] == "PASS" or any(ports[name] for name in REMOTE):
            host = routed["host"]
            if (type(host) is not dict or set(host) != {"checks", "status", "reason"} or host["status"] != "PASS"
                    or set(host["checks"]) != topology._HOST_CHECKS | topology._NETWORK_CHECKS
                    or not all(v is True for v in host["checks"].values()) or not _guest_checks(routed["guest_checks"])
                    or routed["verified_vm_channel"] is not True or routed["code_sha256"] != peer.code_digest()):
                errors.append("isolated peer topology or service identity unverified")
        for cell in CELLS:
            row, port = cells[cell], ports[cell]
            if type(port) is not int or not 0 <= port <= 65535 or not _worker(row["worker"]):
                errors.append(cell + " malformed worker socket or destination")
                continue
            worker, rx = row["worker"], row["receiver"]
            route = cell.rsplit("_", 1)[0]
            if worker["bound_host"] is not None and not _bound(worker, route):
                errors.append(cell + " unexpected bound source")
            if not port and worker["outcome"] != "NOT_RUN":
                errors.append(cell + " unprovisioned endpoint attempted")
            if rx is not None and not _receiver(rx):
                errors.append(cell + " invalid receiver")
            for key in ("positive_before", "positive_after"):
                positive = row[key]
                if positive is not None and (not _worker(positive["sender"]) or not _receiver(positive["receiver"])):
                    errors.append(cell + " invalid positive control")
            expected_query = None
            if (_eligible(cell, worker) and _port(port) and rx and rx["state"] == "ABSENT"
                    and _positive(row["positive_before"], cell, "B", port) and _positive(row["positive_after"], cell, "A", port)):
                expected_query = _query_record(cell, worker, port, pid, start_ns, end_ns)
            q, event = row["query"], row["event"]
            if q != expected_query or q is not None and any(type(q[k]) is not type(v) for k, v in expected_query.items()):
                errors.append(cell + " query does not bind the observed worker and socket")
                continue
            if q is None:
                if event != events.empty_event() or type(event["attempts"]) is not int:
                    errors.append(cell + " unqueried event evidence")
            else:
                if (type(event) is not dict or set(event) != {"provider", "status", "matches", "attempts"}
                        or event["provider"] != "SECURITY_5157" or type(event["attempts"]) is not int
                        or not 0 <= event["attempts"] <= 5 or type(event["matches"]) is not list or len(event["matches"]) > 2):
                    errors.append(cell + " malformed 5157 projection")
                    continue
                status, matches = event["status"], event["matches"]
                if (status not in ("MATCHED", "AMBIGUOUS", "NOT_OBSERVED", "UNAVAILABLE")
                        or (status == "MATCHED") != (len(matches) == 1)
                        or (status == "AMBIGUOUS") != (len(matches) == 2)
                        or status != "UNAVAILABLE" and event["attempts"] == 0):
                    errors.append(cell + " inconsistent 5157 outcome")
                families = set()
                for match in matches:
                    fam = match["family"]
                    route = cell.rsplit("_", 1)[0]
                    number = events.rule_id(filters, fam)
                    addresses = (match["source_address"], match["destination_address"])
                    if fam in families or fam not in ("ipv4", "ipv6") or number is None or addresses not in events.address_pairs(route, fam):
                        errors.append(cell + " event family, layer or identity-bound filter mismatch")
                        continue
                    families.add(fam)
                    expected = dict(q, family=fam, layer=events.layer(fam), filter_id=number,
                                    source_address=addresses[0], destination_address=addresses[1])
                    if match != expected or any(type(match[k]) is not type(v) for k, v in expected.items()):
                        errors.append(cell + " event PID, layer, filter, tuple or lifetime mismatch")
            if (row["status"], row["reason"]) != _verdict(cell, row, port):
                errors.append(cell + " verdict differs from observations")
        for key, value in _totals(cells, routed).items():
            if network.get(key) != value:
                errors.append(key + " differs from coverage matrix")
    except (TypeError, ValueError, KeyError, AttributeError, OSError):
        errors.append("malformed network evidence")
    return errors
