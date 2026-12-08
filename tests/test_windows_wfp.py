"""Falsify store matches with synthetic native structures, independent of host audit settings."""
import ctypes as ct
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID
from xml.etree import ElementTree

from asc import dev_windows_wfp as wfp
from asc import dev_windows_loopback_audit as audit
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
            with patch.object(wfp, "_read", return_value=None) as read, patch.object(wfp.time, "sleep") as sleep:
                row = wfp.observe_wfp_drop(*args)
                self.assertEqual((row["status"], row["loopback"]), ("NOT_OBSERVED", False))
                self.assertEqual(read.call_count, 2)
                self.assertEqual(read.call_args_list[0], read.call_args_list[1])
                sleep.assert_called_once_with(0.35)
            with patch.object(wfp, "_read", side_effect=wfp._NativeError(5)):
                row = wfp.observe_wfp_drop(*args)
                self.assertEqual((row["status"], row["native_error"], row["policy_modified"]),
                                 ("UNAVAILABLE", 5, False))

    def test_5157_query_adds_source_port_only_when_known(self):
        args = (774, 50500, r"\Device\HarddiskVolume3\asc-cpython-x\python.exe", 1200, 1500)
        self.assertIn("Data[@Name='SourcePort']=50317", _query(*args, source_port=50317))
        with self.assertRaises(ValueError):
            _query(*args, source_port=0)

    def test_desktop_event_requires_own_filter_and_full_outbound_flow(self):
        event, detail, storage, app_id = self._event(3)
        header = event.header
        header.flags = 0x013f  # Desktop image without a package SID.
        header.package_sid = None
        header.family = 1  # SDK defines this member only for IP_VERSION_NONE.
        params = (3, app_id, None, None, 6, 50127, 50227, 1200, 1500)
        self.assertTrue(wfp._matches(event, *params, filter_id=370))
        self.assertFalse(wfp._matches(event, *params, filter_id=371))
        for obj, field, bad in (
                (header, "version", 1), (header, "flags", 0x011f), (header, "protocol", 17),
                (header.local, "v4", 0x7f000002), (header.remote, "v4", 0x7f000002),
                (header, "local_port", 50227), (header, "remote_port", 50127),
                (header.time, "low", 1501), (detail, "loopback", 0), (detail, "direction", 0x3900)):
            original = getattr(obj, field)
            setattr(obj, field, bad)
            with self.subTest(field=field):
                self.assertFalse(wfp._matches(event, *params, filter_id=370))
            setattr(obj, field, original)
        storage[0] = b"X"
        self.assertFalse(wfp._matches(event, *params, filter_id=370))

    def test_desktop_providers_retry_same_filter_pid_image_window_and_full_flow(self):
        path = r"C:\Temp\asc-cpython-123\python.exe"
        image = r"\Device\HarddiskVolume4\temp\asc-cpython-123\python.exe"
        args = (path, 1474, 17, 50501, 50502, 120000, 150000, 388)
        with (patch.object(wfp.sys, "platform", "win32"), patch.object(wfp.time, "sleep") as sleep,
              patch.object(wfp, "_read", side_effect=[None, "CLASSIFY_DROP"]) as reader,
              patch.object(audit, "_device_image", return_value=image),
              patch.object(audit, "_has_match", side_effect=[False, True]) as query):
            row = wfp.observe_calibration_drop(*args)
        self.assertTrue(row["read_only"])
        self.assertEqual(row["wfp"]["event_type"], "CLASSIFY_DROP")
        for key in ("wfp", "security_5157"):
            self.assertEqual((row[key]["status"], row[key]["matched_filter_id"]), ("MATCHED", 388))
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(reader.call_args_list[0], reader.call_args_list[1])
        self.assertEqual(query.call_count, 2)
        self.assertEqual(query.call_args_list[0], query.call_args_list[1])
        sleep.assert_called_once()
        selector = ElementTree.fromstring(query.call_args.args[0]).findtext("Query/Select")
        for term in ("EventID=5157", "Microsoft-Windows-Security-Auditing", "Data[@Name='ProcessID']=1474",
                     "Data[@Name='Protocol']=17", "Data[@Name='SourcePort']=50501", "Data[@Name='DestPort']=50502",
                     "Data[@Name='FilterRTID']=388", "Data[@Name='Direction']='%%14593'",
                     "Data[@Name='SourceAddress']='127.0.0.1'", "Data[@Name='DestAddress']='127.0.0.1'",
                     image.lower(), "@SystemTime >= '", "@SystemTime <= '"):
            self.assertIn(term, selector)

    def test_incomplete_calibration_returns_no_evidence_and_never_opens_providers(self):
        args = [r"C:\Temp\asc-cpython-123\python.exe", 1474, 6, 50501, 50502, 120000, 150000, 388]
        with (patch.object(wfp.sys, "platform", "win32"), patch.object(wfp, "_read") as reader,
              patch.object(audit, "_has_match") as query):
            for index, value in ((0, "python.exe"), (1, True), (2, 9), (3, 0), (4, None),
                                 (5, 151000), (6, 31_000_150_000), (7, 0), (7, 2**64)):
                invalid = args.copy()
                invalid[index] = value
                row = wfp.observe_calibration_drop(*invalid)
                for key in ("wfp", "security_5157"):
                    self.assertEqual((row[key]["status"], row[key]["matched_filter_id"]), ("UNAVAILABLE", None))
            reader.assert_not_called()
            query.assert_not_called()

    def test_dedicated_control_waits_for_ingestion_without_extending_its_match_window(self):
        args = (r"C:\Temp\asc-cpython-123\python.exe", 9960, 6, 59926, 59924, 120000, 150000, 75450)
        image = r"\Device\HarddiskVolume4\temp\asc-cpython-123\python.exe"
        for final, expected in ((True, "MATCHED"), (False, "NOT_OBSERVED")):
            with (self.subTest(expected=expected), patch.object(wfp.sys, "platform", "win32"),
                  patch.object(wfp.time, "sleep") as sleep, patch.object(wfp, "_read", return_value=None) as native,
                  patch.object(audit, "_device_image", return_value=image) as get_image,
                  patch.object(audit, "_query", wraps=audit._query) as selector,
                  patch.object(audit, "_has_match", side_effect=[False] * 4 + [final]) as query):
                row = wfp.observe_calibration_drop(*args, wait_for_audit=True)
            self.assertEqual(row["security_5157"]["status"], expected)
            self.assertEqual(row["security_5157"]["matched_filter_id"], 75450 if final else None)
            self.assertEqual(row["security_query_attempts"], 5)
            self.assertEqual(native.call_count, 2)
            get_image.assert_called_once()
            selector.assert_called_once_with(9960, 59924, image, 120000, 150000, 59926, protocol=6, filter_id=75450)
            self.assertEqual(len({call.args[0] for call in query.call_args_list}), 1)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.35, 0.85, 1.8, 3.0])
