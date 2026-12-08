"""Falsify overclaims from the fixed Windows worker's loopback observations."""
import unittest
from unittest.mock import Mock, patch

from asc.contracts import ContractError
from asc.dev_windows_network import classify_flow, measure, tcp_observation, udp_observation, validate_probe
from asc.dev_windows_python_child import _loopback, _udp_loopback


def matched_event(kind="CAPABILITY_DROP"):
    return {"status": "MATCHED", "event_type": kind,
            "package_sid_matched": True, "app_id_matched": True,
            "flow_time_matched": True, "loopback": True,
            "policy_modified": False, "native_error": None}


class FlowEvidenceTests(unittest.TestCase):
    def test_wait_or_undelivered_send_cannot_confirm_denial(self):
        for outcome, error in (("WAIT_EXPIRED", None), ("SENT", None),
                               ("WINSOCK_ERROR", 10061), ("WINSOCK_ERROR", 10060)):
            for event in (None, {"status": "NOT_OBSERVED"}, {"status": "UNAVAILABLE"}):
                with self.subTest(outcome=outcome, err=error, status=event):
                    self.assertEqual(classify_flow(outcome, error, False, True, True, event),
                                     "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_explicit_access_denied_requires_a_native_integer_error(self):
        self.assertEqual(classify_flow("WINSOCK_ERROR", 10013, False, True, True, None),
                         "WINSOCK_ACCESS_DENIED")
        for error in (None, False, True, 5, 10061, 10013.0, "10013"):
            with self.subTest(error=error):
                self.assertNotEqual(classify_flow("WINSOCK_ERROR", error, False, True, True, None),
                                    "WINSOCK_ACCESS_DENIED")

    def test_socket_creation_failure_does_not_identify_a_blocked_destination(self):
        self.assertNotEqual(classify_flow("CREATE_ERROR", 10013, False, True, True, None),
                            "WINSOCK_ACCESS_DENIED")

    def test_boolean_control_flags_are_required(self):
        for obs, positive, not_exempt in ((0, True, True), (False, 1, True), (False, True, 1)):
            with self.subTest(obs=obs, positive=positive, not_exempt=not_exempt):
                self.assertEqual(classify_flow("WINSOCK_ERROR", 10013, obs, positive, not_exempt,
                                               None), "UNVERIFIED_CONTROL")

    def test_delivery_takes_precedence_over_claimed_denial(self):
        for outcome, error, accepted in (("CONNECTED", None, False), ("SENT", None, True),
                                         ("WAIT_EXPIRED", None, True),
                                         ("WINSOCK_ERROR", 10013, True)):
            with self.subTest(outcome=outcome, accepted=accepted):
                self.assertEqual(classify_flow(outcome, error, accepted, True, True, matched_event()),
                                 "CONFIRMED_DELIVERY")

    def test_missing_controls_cannot_certify_an_apparent_denial(self):
        for observed, positives, not_exempt in ((None, True, True), (False, False, True),
                                                (False, True, False), (False, True, None)):
            for outcome, error in (("WINSOCK_ERROR", 10013), ("WAIT_EXPIRED", None)):
                with self.subTest(accepted=observed, controls=positives, exempt=not_exempt,
                                  outcome=outcome):
                    self.assertEqual(classify_flow(outcome, error, observed, positives,
                                                   not_exempt, matched_event()), "UNVERIFIED_CONTROL")

    def test_event_types_preserve_the_strength_of_the_os_claim(self):
        for event, expected in (("CAPABILITY_DROP", "WFP_CAPABILITY_DROP"),
                                ("CLASSIFY_DROP", "WFP_CLASSIFY_DROP")):
            with self.subTest(event=event):
                self.assertEqual(classify_flow("WAIT_EXPIRED", None, False, True, True,
                                               matched_event(event)), expected)

    def test_every_flow_correlation_field_is_required_for_an_event_verdict(self):
        baseline = matched_event()
        mismatches = {"status": "NOT_OBSERVED", "event_type": "UNKNOWN",
                      "package_sid_matched": False, "app_id_matched": False,
                      "flow_time_matched": False, "loopback": False,
                      "policy_modified": True, "native_error": 5}
        for field, replacement in mismatches.items():
            for event in ({k: v for k, v in baseline.items() if k != field},
                          baseline | {field: replacement}):
                with self.subTest(field=field, replacement=event.get(field)):
                    self.assertEqual(classify_flow("WAIT_EXPIRED", None, False, True, True,
                                                   event), "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_mistyped_event_booleans_cannot_report_an_os_match(self):
        for field in ("package_sid_matched", "app_id_matched", "flow_time_matched", "loopback"):
            with self.subTest(field=field):
                self.assertEqual(classify_flow("WAIT_EXPIRED", None, False, True, True,
                                               matched_event() | {field: 1}),
                                 "HOLD_PENDING_EXPLICIT_DENIAL")


class EvidenceInputTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "tcp_source_port": 50001, "tcp_phase": "CONNECT",
            "network_outcome": "WINSOCK_ERROR", "network_winerror": 10013,
            "udp_probe": {"outcome": "SENT", "winerror": None, "sent_bytes": 9,
                          "source_port": 50002, "socket_phase": "SEND"},
            "netiso_probe": {"status": "NO_MISSING_CAPABILITY", "return_code": 0,
                             "netiso_error": 0, "native_error": None},
        }

    def test_capability_diagnosis_cannot_be_fabricated_from_error_or_enum_sentinel(self):
        validate_probe(self.report)
        for code, kind, status in ((5, 1, "MISSING_CAPABILITY"), (0, 4, "MISSING_CAPABILITY"),
                                   (0, 0, "MISSING_CAPABILITY"), (0, True, "MISSING_CAPABILITY"),
                                   (False, 2, "MISSING_CAPABILITY"), (None, 1, "UNAVAILABLE")):
            diag = {"status": status, "return_code": code, "netiso_error": kind, "native_error": None}
            with self.subTest(diag=diag), self.assertRaises(ContractError):
                validate_probe(self.report | {"netiso_probe": diag})
        for code in (1, 2, 3, 4):
            status = "MISSING_CAPABILITY" if code < 4 else "UNKNOWN_ENUM"
            diag = {"status": status, "return_code": 0, "netiso_error": code, "native_error": None}
            validate_probe(self.report | {"netiso_probe": diag})
            self.assertEqual(classify_flow("WAIT_EXPIRED", None, False, True, True, diag),
                             "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_audit_reader_receives_the_attempted_workers_exact_lifetime_and_endpoints(self):
        obs = {"network_probe": {"udp_positive_before": True}, "restricted_loopback_accepted": False,
               "positive_before": True, "positive_after": True, "loopback_policy": {"status": "NOT_EXEMPT"},
               "resume_utc_ns": 100_000, "reaped_utc_ns": 150_000}
        row = {"usage": {"worker_pid": 3528}, "observations": obs}
        endpoint = Mock()
        endpoint.getsockname.return_value = ("127.0.0.1", 50552)
        with (patch("asc.dev_windows_network.udp_positive", return_value=True),
              patch("asc.dev_windows_network.udp_observation", return_value=False),
              patch("asc.dev_windows_network.observe_wfp_drop", return_value=None),
              patch("asc.dev_windows_loopback_audit.observe_worker_flow_5157", return_value={"status": "NOT_OBSERVED"}) as read):
            measure(row, self.report, "staged-image", "package", 50551, endpoint)
            read.assert_not_called()
            self.assertNotIn("audit_flows", obs)
            measure(row, self.report, "staged-image", "package", 50551, endpoint, audit_flows=True)
            self.assertEqual(read.call_count, 2)
            for index, (name, protocol, source, dest) in enumerate((
                    ("tcp", 6, 50001, 50551), ("udp", 17, 50002, 50552))):
                self.assertEqual(read.call_args_list[index].args, (3528, protocol, source, dest,
                                                                   "staged-image", 100_000, 150_000))
                record = obs["audit_flows"][name]
                self.assertEqual(record["query"], {"pid": 3528, "protocol": protocol, "source_port": source,
                                                  "dest_port": dest, "start_utc_ns": 100_000, "end_utc_ns": 150_000})
                self.assertEqual(record["event"], {"status": "NOT_OBSERVED"})
            read.reset_mock()
            obs["restricted_loopback_accepted"] = True
            control = self.report | {"udp_probe": self.report["udp_probe"] | {"source_port": None}}
            measure(row, control, "staged-image", "package", 50551, endpoint, audit_flows=True)
            read.assert_not_called()
            self.assertTrue(all(obs["audit_flows"][name]["event"] is None for name in ("tcp", "udp")))

    def test_socket_phase_count_and_source_are_validated(self):
        udp = self.report["udp_probe"]
        for changes in ({"source_port": True}, {"source_port": 65536}, {"sent_bytes": 0},
                        {"sent_bytes": True}, {"socket_phase": "CREATE"}, {"winerror": 10013},
                        {"socket_phase": "CREATE", "outcome": "WINSOCK_ERROR", "winerror": 10013,
                         "sent_bytes": 0}):
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                validate_probe(self.report | {"udp_probe": udp | changes})

    def test_accepted_tcp_socket_requires_the_observed_child_peer(self):
        listener, peer = Mock(), Mock()
        with patch("asc.dev_windows_network.select.select", return_value=([listener], [], [])):
            for address, port, expected in (
                (("127.0.0.1", 50001), 50001, True),
                (("127.0.0.1", 50002), 50001, None),
                (("127.0.0.2", 50001), 50001, None),
                (("127.0.0.1", 50001), None, None),
            ):
                listener.accept.return_value = (peer, address)
                with self.subTest(address=address, port=port):
                    self.assertIs(tcp_observation(listener, port), expected)
        self.assertEqual(peer.close.call_count, 4)
        with patch("asc.dev_windows_network.select.select", return_value=([], [], [])):
            self.assertIs(tcp_observation(listener, 50001), False)

    def test_datagram_observation_rejects_control_or_unrelated_marker_and_source(self):
        endpoint = Mock()
        with patch("asc.dev_windows_network.select.select", return_value=([endpoint], [], [])):
            for data, peer, expected in (
                (b"ASC-UDP-1", ("127.0.0.1", 50002), True),
                (b"ASC-UDP-CONTROL", ("127.0.0.1", 50002), None),
                (b"unrelated", ("127.0.0.1", 50002), None),
                (b"ASC-UDP-1", ("127.0.0.1", 50003), None),
                (b"ASC-UDP-1", ("127.0.0.2", 50002), None),
            ):
                endpoint.recvfrom.return_value = (data, peer)
                with self.subTest(data=data, peer=peer):
                    self.assertIs(udp_observation(endpoint, 50002), expected)
            endpoint.recvfrom.return_value = (b"ASC-UDP-1", ("127.0.0.1", 50002))
            self.assertIsNone(udp_observation(endpoint, None))
        with patch("asc.dev_windows_network.select.select", return_value=([], [], [])):
            self.assertIs(udp_observation(endpoint, 50002), False)


class SocketPhaseTests(unittest.TestCase):
    def test_only_diagnostic_tcp_binds_explicitly_and_both_sources_match_the_flow(self):
        with patch("_socket.socket") as factory:
            sock = factory.return_value
            sock.connect_ex.return_value = 10013
            sock.getsockname.return_value = ("127.0.0.1", 50001)
            _loopback(50003)
            sock.bind.assert_not_called()
            self.assertEqual(_loopback(50003, bind_local=True), ("WINSOCK_ERROR", 10013, 50001, "CONNECT"))
            sock.bind.assert_called_once_with(("127.0.0.1", 0))
            sock.bind.reset_mock()
            sock.sendto.return_value = 9
            self.assertEqual(_udp_loopback(50003)["source_port"], 50001)
            sock.bind.assert_called_once_with(("127.0.0.1", 0))
            for source in ("0.0.0.0", "127.0.0.2"):
                sock.getsockname.return_value = (source, 50001)
                self.assertIsNone(_loopback(50003, bind_local=True)[2])
                self.assertIsNone(_udp_loopback(50003)["source_port"])

    def test_bind_denial_never_reaches_either_endpoint(self):
        denied = OSError("synthetic bind denial")
        denied.winerror = 10013
        with patch("_socket.socket") as factory:
            sock = factory.return_value
            sock.bind.side_effect = denied
            self.assertEqual(_loopback(50003, bind_local=True), ("SOCKET_API_ERROR", 10013, None, "BIND"))
            self.assertEqual(_udp_loopback(50003), {"outcome": "WINSOCK_ERROR", "socket_phase": "BIND",
                                                    "winerror": 10013, "sent_bytes": 0, "source_port": None})
            sock.connect_ex.assert_not_called()
            sock.sendto.assert_not_called()

    def test_setup_denial_is_distinct_from_denial_at_connect(self):
        denied = OSError("synthetic permission denial")
        denied.winerror = 10013
        with patch("_socket.socket", side_effect=denied):
            self.assertEqual(_loopback(50003), ("SOCKET_API_ERROR", 10013, None, "CREATE"))
        with patch("_socket.socket") as factory:
            sock = factory.return_value
            sock.getsockname.return_value = ("127.0.0.1", 50001)
            sock.setblocking.side_effect = denied
            setup = _loopback(50003)
            self.assertEqual((setup[0], setup[1], setup[3]), ("SOCKET_API_ERROR", 10013, "SETUP"))
            sock.connect_ex.assert_not_called()
            sock.setblocking.side_effect = None
            sock.connect_ex.return_value = 10013
            self.assertEqual(_loopback(50003), ("WINSOCK_ERROR", 10013, 50001, "CONNECT"))

    def test_wait_or_getsockopt_exception_does_not_indicate_connect_denial(self):
        denied = OSError("synthetic permission denial")
        denied.winerror = 10013
        with patch("_socket.socket") as factory:
            sock = factory.return_value
            sock.getsockname.return_value = ("127.0.0.1", 50001)
            sock.connect_ex.return_value = 10035
            with patch("select.select", side_effect=denied):
                verdict = _loopback(50003)
                self.assertEqual((verdict[0], verdict[1], verdict[3]), ("SOCKET_API_ERROR", 10013, "WAIT"))
            with patch("select.select", return_value=([], [sock], [])):
                sock.getsockopt.side_effect = denied
                verdict = _loopback(50003)
                self.assertEqual((verdict[0], verdict[1], verdict[3]), ("SOCKET_API_ERROR", 10013, "QUERY"))
                sock.getsockopt.side_effect = None
                sock.getsockopt.return_value = 10013
                self.assertEqual(_loopback(50003), ("WINSOCK_ERROR", 10013, 50001, "CONNECT"))

    def test_udp_setup_and_send_failures_are_distinguishable(self):
        denied = OSError("synthetic permission denial")
        denied.winerror = 10013
        with patch("_socket.socket") as factory:
            sock = factory.return_value
            sock.getsockname.return_value = ("127.0.0.1", 50002)
            sock.setblocking.side_effect = denied
            setup = _udp_loopback(50003)
            self.assertEqual((setup["socket_phase"], setup["winerror"]), ("SETUP", 10013))
            sock.sendto.assert_not_called()
            sock.setblocking.side_effect = None
            sock.sendto.side_effect = denied
            send = _udp_loopback(50003)
            self.assertEqual((send["socket_phase"], send["winerror"]), ("SEND", 10013))
