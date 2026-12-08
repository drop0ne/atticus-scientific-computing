"""Exercise query scoping and fail-closed interpretation without a real Security log."""
import unittest
from unittest.mock import patch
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
        self.assertEqual(len(query.findall("Query/Select")), 1)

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

    def test_non_windows_access_returns_without_opening_log(self):
        with patch.object(audit.sys, "platform", "linux"), patch.object(audit, "_has_match") as probe:
            row = audit.observe_loopback_block(774, 50500, "fixture", _START, _END)
            self.assertEqual(row["status"], "UNAVAILABLE")
            probe.assert_not_called()
