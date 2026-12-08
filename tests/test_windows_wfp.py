"""Falsify store matches with synthetic native structures, independent of host audit settings."""
import ctypes as ct
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from asc import dev_windows_wfp as wfp
from asc.dev_windows_loopback_audit import _query


class WfpTests(TestCase):
    def test_every_query_restricts_exact_app_drop_flow_and_time(self):
        for kind in (3, 7):
            query = wfp._template(ct.c_void_p(1000), 6, 50127, 50227, 1200, 1500, kind)
            self.assertEqual((query.start.low, query.end.low, query.count), (1200, 1500, 7))
            conditions = {str(UUID(bytes_le=bytes(row.key))): row for row in query.conditions[:query.count]}
            self.assertEqual(set(conditions), set(wfp._KEYS.values()))
            for key, expected in (("protocol", 6), ("local_address", 0x7f000001), ("remote_address", 0x7f000001),
                                  ("local_port", 50127), ("remote_port", 50227), ("event_type", kind)):
                row = conditions[wfp._KEYS[key]]
                self.assertEqual(row.match, 0)
                self.assertEqual(row.value.value.uint32, expected)
            app = conditions[wfp._KEYS["app"]]
            self.assertEqual((app.match, app.value.type, app.value.value.pointer), (0, 12, 1000))

    def _event(self, kind):
        app_id = b"synthetic unique staged image"
        app = ct.create_string_buffer(app_id)
        event = wfp._Event()
        h = event.header
        h.time = wfp._FileTime.from_ticks(1350)
        h.flags = 0x053f
        h.protocol = 6
        h.local.v4 = h.remote.v4 = 0x7f000001
        h.local_port, h.remote_port = 50127, 50227
        h.app = wfp._Blob(len(app_id), ct.addressof(app))
        h.package_sid = 140
        detail = wfp._CapabilityDrop() if kind == 7 else wfp._ClassifyDrop()
        detail.filter, detail.loopback = 370, 1
        if kind == 3:
            detail.direction = 0x3901
        event.type = kind
        event.detail = ct.addressof(detail)
        # These objects retain the fake API-owned native buffers for the entire test.
        return event, detail, app, app_id

    def test_evidence_requires_all_keys_flags_direction_and_drop(self):
        for kind in (7, 3):
            event, detail, storage, app_id = self._event(kind)
            params = (kind, app_id, 140, lambda a,b: a == b, 6, 50127, 50227, 1200, 1500)
            self.assertTrue(wfp._matches(event, *params))
            for obj, name, wrong in [
                (event, "type", 5), (event.header, "protocol", 17),
                (event.header, "local_port", 50128), (event.header, "remote_port", 50228),
                (event.header, "flags", 0x013f), (event.header, "package_sid", 150),
                (event.header, "version", 1), (event.header.local, "v4", 0x7f000002),
                (event.header.time, "low", 1501), (detail, "filter", 0), (detail, "loopback", 0),
            ]:
                with self.subTest(kind=kind,name=name):
                    original = getattr(obj, name)
                    setattr(obj, name, wrong)
                    self.assertFalse(wfp._matches(event, *params))
                    setattr(obj, name, original)
            storage[0] = b"X"
            self.assertFalse(wfp._matches(event, *params))
            storage[0] = b"s"
            if kind == 3:
                detail.direction = 0x3900
            else:
                detail.capability = 99
            self.assertFalse(wfp._matches(event, *params))

    def test_missing_port_and_unavailable_store_do_not_widen_query(self):
        args = [r"C:\Temp\asc-cpython-123\python.exe", ct.c_void_p(80), 17, 50300, 50400, 5000, 6500]
        with patch.object(wfp.sys, "platform", "win32"):
            with patch.object(wfp, "_read") as read:
                for bad in (None, 0, 65536, True):
                    invalid = args.copy()
                    invalid[3] = bad
                    self.assertEqual(wfp.observe_wfp_drop(*invalid)["status"], "UNAVAILABLE")
                read.assert_not_called()
            with patch.object(wfp, "_read", return_value=None) as read:
                row = wfp.observe_wfp_drop(*args)
                self.assertEqual((row["status"], row["loopback"]), ("NOT_OBSERVED", False))
                read.assert_called_once()
            with patch.object(wfp, "_read", side_effect=wfp._NativeError(5)):
                row = wfp.observe_wfp_drop(*args)
                self.assertEqual((row["status"], row["native_error"], row["policy_modified"]),
                                 ("UNAVAILABLE", 5, False))

    def test_5157_query_adds_source_port_only_when_known(self):
        args = (774, 50500, r"\Device\HarddiskVolume3\asc-cpython-x\python.exe", 1200, 1500)
        self.assertIn("Data[@Name='SourcePort']=50317", _query(*args, source_port=50317))
        with self.assertRaises(ValueError):
            _query(*args, source_port=0)
