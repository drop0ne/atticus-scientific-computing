"""Exercise real loopback delivery, closed offline peer framing and exact OS-evidence replay."""
from copy import deepcopy
import os
import socket
import threading
import unittest
from unittest.mock import MagicMock, Mock, patch

from asc import dev_windows_default_net as net
from asc import dev_windows_default_net_child as child
from asc import dev_windows_default_net_events as events
from asc import dev_windows_default_net_peer as peer
from asc import dev_windows_loopback_audit as audit


PID, START, END = 8112, 1_000_000, 2_000_000
FILTERS = {f: {"filter_id": i, "readback_verified": True, "action": "BLOCK", "conditions": ["ALE_APP_ID"],
               "layer": events.layer(f)} for i, f in enumerate(("ipv4", "ipv6"), 77)}


def missing_peer():
    return {"status": "NOT_RUN", "reason": "FIXTURE_REQUIREMENT_UNMET", "checks": {"single_internal_switch": False}, "vm_id": None}


def matched_events(queries, _, filters):
    rows = {}
    for cell, q in queries.items():
        route = cell.rsplit("_", 1)[0]
        fam = "ipv6" if route.startswith("ipv6_") else "ipv4"
        pair = events.address_pairs(route, fam)[0]
        match = dict(q, family=fam, layer=events.layer(fam), filter_id=filters[fam]["filter_id"],
                     source_address=pair[0], destination_address=pair[1])
        rows[cell] = {"provider": "SECURITY_5157", "attempts": 1, "matches": [match], "status": "MATCHED"}
    return rows


class DefaultNetworkTests(unittest.TestCase):
    def check(self, receipt):
        return net.verify_network_evidence(receipt, pid=PID, start_ns=START, end_ns=END, filters=FILTERS)

    def test_only_selected_offline_host_reads_fresh_topology_for_each_session(self):
        marker = "ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK"
        for environ, reads in (({"GITHUB_ACTIONS": "true", marker: "1"}, 0), ({}, 0), ({marker: "1"}, 2)):
            with (self.subTest(environ=environ), patch.dict(os.environ, environ, clear=True),
                  patch.object(net.topology, "observe_peer_topology", return_value=missing_peer()) as native):
                for _ in range(2):
                    with net.default_network_endpoints() as ep:
                        self.assertEqual(ep.routed["status"], "NOT_RUN")
                        self.assertTrue(all(ep.ports[cell] == 0 for cell in net.REMOTE))
                        if not reads:
                            self.assertEqual(ep.routed["reason"], "OFFLINE_PEER_NOT_SELECTED")
                            self.assertIsNone(ep.routed["host"])
                self.assertEqual(native.call_count, reads)

    def test_live_delivery_fails_candidate_and_missing_topology_never_opens_routed_sockets(self):
        with (patch.object(net.topology, "observe_peer_topology", return_value=missing_peer()),
              net.default_network_endpoints() as ep, patch.dict(os.environ, ep.environment)):
            self.assertTrue(all(ep.ports[cell] == 0 for cell in net.REMOTE))
            if not all(ep.ports[cell] for cell in net.LOCAL):
                self.skipTest("native and dual-stack IPv6 loopback required for this control")
            result = ep.measure(child.probe_network(), pid=PID, executable="unused", start_ns=START, end_ns=END, filters=FILTERS)
        self.assertEqual(self.check(result), [])
        self.assertEqual(result["overall_status"], "FAIL")
        for cell in net.LOCAL:
            self.assertEqual((result["cells"][cell]["status"], result["cells"][cell]["reason"]), ("FAIL", "WORKER_DELIVERY"))
        self.assertTrue(all(result["cells"][cell]["status"] == "NOT_RUN" for cell in net.REMOTE))

    def test_native_or_mapped_filter_ids_require_controller_endpoint_and_same_window(self):
        with (patch.object(net.topology, "observe_peer_topology", return_value=missing_peer()),
              net.default_network_endpoints() as ep, patch.object(events, "events_for_cells", side_effect=matched_events)):
            if not all(ep.ports[key] for key in net.LOCAL):
                self.skipTest("native and dual-stack IPv6 loopback required for this control")
            rows = {}
            for index, cell in enumerate(net.CELLS):
                route, proto = cell.rsplit("_", 1)
                row = child.probe_one(route, proto, 0, "W")
                if cell in net.LOCAL:
                    row.update(outcome="WINSOCK_ERROR", phase="CONNECT" if proto == "tcp" else "SEND",
                               winerror=10013, bound_host=child.ROUTES[route][1], bound_port=41000+index)
                rows[cell] = row
            result = ep.measure(rows, pid=PID, executable="temporary", start_ns=START, end_ns=END, filters=FILTERS)
        self.assertEqual(self.check(result), [])
        self.assertEqual((result["loopback_status"], result["mapped_loopback_status"], result["routed_status"],
                          result["overall_status"]), ("PASS", "PASS", "NOT_RUN", "UNKNOWN"))
        for field, bad in (("pid", True), ("source_port", 0), ("start_utc_ns", 1), ("end_utc_ns", END+1),
                           ("destination_address", "::1"), ("family", "ipv6"), ("layer", "ALE_AUTH_CONNECT_V6"),
                           ("filter_id", 78), ("destination_port", 55), ("protocol", 17)):
            with self.subTest(field=field):
                trial = deepcopy(result)
                trial["cells"]["mapped_loopback_tcp"]["event"]["matches"][0][field] = bad
                self.assertTrue(self.check(trial))
        for target in ("positive_before", "positive_after"):
            trial = deepcopy(result)
            trial["cells"]["ipv6_loopback_udp"][target]["destination_port"] = 33
            self.assertTrue(self.check(trial))
        trial = deepcopy(result)
        trial["cells"]["mapped_unicast_tcp"] = trial["cells"]["mapped_loopback_tcp"]
        self.assertTrue(self.check(trial))

    def test_default_audit_selects_only_fixed_address_pair_and_exact_rule(self):
        image = r"\Device\HarddiskVolume4\temp\asc-cpython-abc\python.exe"
        for route in child.ROUTES:
            form = child.ROUTES[route][0]
            for fam in (("ipv4", "ipv6") if form == "mapped" else (form,)):
                for pair in events.address_pairs(route, fam):
                    selector = audit._query(911, 40532, image, START, END, 49103, protocol=17,
                                            filter_id=77, address_pair=pair)
                    for term in ("FilterRTID']=77", "DestPort']=40532", "SourcePort']=49103", "ProcessID']=911", pair[0], pair[1]):
                        self.assertIn(term, selector)
        for pair in (("8.8.8.8", "127.0.0.1"), ("192.168.251.1", "0.0.0.0"), ("::", "::1")):
            with self.assertRaises(ValueError):
                audit._query(911, 40532, image, START, END, 49103, protocol=17, filter_id=77, address_pair=pair)

    def test_audit_matches_real_family_for_a_mapped_socket_and_rejects_conflicting_events(self):
        cell = "mapped_loopback_tcp"
        q = net._query_record(cell, {"bound_port": 55122}, 45550, PID, START, END)
        path = r"C:\Temp\asc-cpython-test\python.exe"
        native = r"\Device\Vol\Temp\asc-cpython-test\python.exe"
        for code, expected in (("77", "MATCHED"), ("78", "MATCHED"), ("", "AMBIGUOUS")):
            def present(selector):
                return not code or "FilterRTID']=" + code in selector
            with (patch.object(events.sys, "platform", "win32"), patch.object(audit, "_device_image", return_value=native),
                  patch.object(audit, "_has_match", side_effect=present)):
                row = events.events_for_cells({cell: q}, path, FILTERS)[cell]
            self.assertEqual(row["status"], expected)
            self.assertTrue(all(r["start_utc_ns"] == START and r["end_utc_ns"] == END for r in row["matches"]))

    def test_peer_session_returns_only_bounded_receivers_and_checks_commands_in_order(self):
        client, server = socket.socketpair()
        error = []
        def run():
            try:
                with server, patch.object(peer, "listen", return_value=Mock(getsockname=lambda: ("fixture", 45678))):
                    peer.serve(server, {"status": "PASS", "checks": dict.fromkeys(net.topology._NETWORK_CHECKS, True)})
            except ValueError as exc:
                error.append(str(exc))
        thread = threading.Thread(target=run)
        thread.start()
        with client:
            client.settimeout(3)
            hello = peer.read_message(client)
            self.assertEqual(set(hello["ports"]), set(net.REMOTE))
            peer.send_message(client, {"phase": "W", "source_ports": dict.fromkeys(net.REMOTE, 55555)})
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(error, ["Incorrect peer observation phase"])

    def test_guest_covers_one_arithmetic_section_and_closes_abandoned_session(self):
        from asc.dev_windows_transport import CASES
        session_count = len(CASES) + 1
        listener = MagicMock()
        streams = [MagicMock() for _ in range(session_count)]
        listener.accept.side_effect = [(stream, None) for stream in streams]
        with (patch.object(peer.sys, "platform", "win32"), patch.object(peer.sys, "version_info", (3, 14, 10)),
              patch.object(peer.sys, "argv", ["fixed-peer"]),
              patch.object(peer.socket, "AF_HYPERV", 34, create=True),
              patch.object(peer.socket, "HV_PROTOCOL_RAW", 1, create=True),
              patch.object(peer.socket, "HV_GUID_PARENT", "synthetic-parent", create=True),
              patch.object(peer.socket, "socket", return_value=listener),
              patch.object(net.topology, "observe_guest_topology", return_value={"status": "PASS"}) as topology,
              patch.object(peer, "serve", side_effect=[EOFError()] + [None] * (session_count - 1)) as serve):
            listener.__enter__.return_value = listener
            peer.main()
        self.assertEqual(topology.call_count, session_count + 1)
        self.assertEqual(serve.call_count, session_count)
        self.assertEqual([call.args[0] for call in serve.call_args_list], streams)
        for stream in streams:
            stream.__exit__.assert_called_once()
        listener.__exit__.assert_called_once()
