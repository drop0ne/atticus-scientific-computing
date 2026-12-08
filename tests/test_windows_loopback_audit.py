"""Exercise query scoping and fail-closed interpretation without a real Security log."""
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree

from asc import dev_windows_loopback_audit as audit


_IMAGE = r"\Device\HarddiskVolume3\synthetic\staged\python.exe"
_START = 1_800_000_000_000_000_100
_END = _START + 1_000_000_000


class LoopbackAuditTests(unittest.TestCase):
    def test_query_requires_worker_image_flow_provider_time_and_origin(self):
        query = ElementTree.fromstring(audit._query(774, 50500, _IMAGE, _START, _END))
        select = query.find("Query/Select")
        self.assertEqual(select.get("Path"), "Security")
        for term in (
            "EventID=5157", "Microsoft-Windows-Security-Auditing", "Data[@Name='ProcessID']=774",
            "Data[@Name='Protocol']=6", "Data[@Name='Direction']='%%14593'",
            "Data[@Name='SourceAddress']='127.0.0.1'", "Data[@Name='DestAddress']='127.0.0.1'",
            "Data[@Name='DestPort']=50500", _IMAGE.lower(), "AppContainer Loopback",
            "@SystemTime >= '", "@SystemTime <= '",
        ):
            self.assertIn(term, select.text)
        expressions = [node.text for node in query.findall("Query/Select")]
        self.assertTrue(any("Data[@Name='ProcessID']='0x306'" in item for item in expressions))
        for text in expressions:
            for required in ("Data[@Name='ProcessID']", _IMAGE.lower(), "Data[@Name='DestPort']=50500",
                             "AppContainer Loopback", "@SystemTime >=", "@SystemTime <="):
                self.assertIn(required, text)

    def test_rejects_unbounded_window_unsuitable_image_and_bad_parameters(self):
        for args in (
            (True, 50500, _IMAGE, _START, _END), (774, -1, _IMAGE, _START, _END),
            (774, 50500, _IMAGE, _END, _START), (774, 50500, _IMAGE, _START, _START + 31_000_000_000),
            (774, 50500, "python.exe", _START, _END),
            (774, 50500, _IMAGE.replace("staged", "invalid'"), _START, _END),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                audit._query(*args)

    def test_only_matching_event_can_supply_filter_origin(self):
        with patch.object(audit.sys, "platform", "win32"), patch.object(audit, "_device_image", return_value=_IMAGE):
            for found, status, origin in ((True, "MATCHED", "AppContainer Loopback"),
                                          (False, "NOT_OBSERVED", None)):
                with patch.object(audit, "_has_match", return_value=found) as probe:
                    row = audit.observe_loopback_block(774, 50500, "fixture", _START, _END)
                self.assertEqual((row["status"], row["filter_origin"]), (status, origin))
                self.assertIs(row["policy_modified"], False)
                probe.assert_called_once()
            with patch.object(audit, "_has_match", side_effect=PermissionError):
                row = audit.observe_loopback_block(774, 50500, "fixture", _START, _END)
                self.assertEqual(row["status"], "UNAVAILABLE")
                self.assertIsNone(row["filter_origin"])

    def test_exact_tcp_and_udp_queries_bind_full_flow_on_every_pid_variant(self):
        for protocol in (6, 17):
            args = (8106, 52140, _IMAGE, _START, _END, 50317)
            xml = audit._query(*args, protocol=protocol, origin="EXACT_FLOW")
            selections = ElementTree.fromstring(xml).findall("Query/Select")
            terms = ("EventID=5157", "Security-Auditing", "Data[@Name='ProcessID']",
                     "Data[@Name='SourceAddress']='127.0.0.1'", "Data[@Name='DestAddress']='127.0.0.1'",
                     "Data[@Name='SourcePort']=50317", "Data[@Name='DestPort']=52140", _IMAGE.lower(),
                     f"Data[@Name='Protocol']={protocol}", "Data[@Name='Direction']='%%14593'",
                     audit._stamp(_START), audit._stamp(_END))
            for select in selections:
                self.assertEqual(select.get("Path"), "Security")
                self.assertTrue(all(term in select.text for term in terms))
                self.assertNotIn("FilterOrigin", select.text)
            guarded = audit._query(*args, protocol=protocol, filter_id=991)
            for select in ElementTree.fromstring(guarded).findall("Query/Select"):
                self.assertIn("Data[@Name='FilterRTID']=991", select.text)
                self.assertTrue(all(term in select.text for term in terms))

    def test_flow_origin_and_retries_never_expand_scope(self):
        exe = r"C:\example\asc-cpython-a2bcde15\python.exe"
        args = (1234, 17, 50222, 51223, exe, _START, _END)
        cases = [
            ([False, False, False], "NOT_OBSERVED", None),
            ([False, True, True], "MATCHED", "APPCONTAINER_LOOPBACK"),
            ([True, False, True], "MATCHED", "OTHER_DOCUMENTED_BLOCK"),
            ([True, False, False], "MATCHED", "UNATTRIBUTED"),
        ]
        with (patch.object(audit.sys, "platform", "win32"),
              patch.object(audit, "_device_image", return_value=_IMAGE), patch.object(audit.time, "sleep")):
            for answers, status, origin in cases:
                with self.subTest(origin=origin), patch.object(audit, "_has_match", side_effect=answers) as read:
                    row = audit.observe_worker_flow_5157(*args)
                    self.assertEqual((row["status"], row["origin_class"]), (status, origin))
                    self.assertIs(row["policy_modified"], False)
                    queries = [call.args[0] for call in read.call_args_list]
                    for query in queries:
                        self.assertIn(audit._stamp(_START), query)
                        self.assertIn(audit._stamp(_END), query)
                        self.assertIn("Data[@Name='SourcePort']=50222", query)
                        self.assertIn("Data[@Name='DestPort']=51223", query)
                    if answers[0] is False:
                        self.assertEqual(queries[0], queries[1])
            for invalid in ((1234, 17, None, 51223, exe, _START, _END),
                            (1234, 1, 50000, 51223, exe, _START, _END),
                            (1234, 6, 50000, 51223, r"C:\Apps\python.exe", _START, _END)):
                with patch.object(audit, "_has_match") as read:
                    self.assertEqual(audit.observe_worker_flow_5157(*invalid)["status"], "UNAVAILABLE")
                    read.assert_not_called()

    def test_busy_native_cursor_is_resumed_and_timeout_is_not_an_empty_log(self):
        event, count = audit.ctypes.c_void_p(), audit.ctypes.c_uint32()
        for outcomes, errors, expected in (([0, 1], [1460], True), ([0, 0], [1460, 259], False)):
            next_event = Mock(side_effect=outcomes)
            with patch.object(audit.ctypes, "get_last_error", side_effect=errors, create=True):
                self.assertIs(audit._next_match(next_event, 456, event, count), expected)
            self.assertEqual([c.args[0] for c in next_event.call_args_list], [456, 456])
            self.assertEqual([c.args[3] for c in next_event.call_args_list], [750, 1500])
        with (patch.object(audit.ctypes, "get_last_error", return_value=1460, create=True),
              patch.object(audit.ctypes, "WinError", return_value=OSError(1460, "timeout"), create=True),
              self.assertRaises(OSError)):
            audit._next_match(Mock(return_value=0), 456, event, count)

    def test_non_windows_access_returns_without_opening_log(self):
        with patch.object(audit.sys, "platform", "linux"), patch.object(audit, "_has_match") as probe:
            row = audit.observe_loopback_block(774, 50500, "fixture", _START, _END)
            self.assertEqual(row["status"], "UNAVAILABLE")
            probe.assert_not_called()
