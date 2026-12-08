"""Independent counterexamples for the fixed Windows telemetry calibration."""
import ctypes as ct
import unittest

from asc import dev_windows_wfp as wfp
from asc.dev_windows_calibration_check import _provider


class NativeHeaderTests(unittest.TestCase):
    @unittest.skipUnless(ct.sizeof(ct.c_void_p) == 8, "the reviewed native ABI is x64")
    def test_header2_and_event2_x64_sdk_layout(self):
        # SDK fwpmtypes.h: header2 contains two 16-byte address unions and
        # a native-pointer-aligned FWP_BYTE_BLOB. EVENT2 has one pointer union.
        offsets = {"time": 0, "flags": 8, "version": 12, "protocol": 16, "local": 20,
                   "remote": 36, "local_port": 52, "remote_port": 54, "scope": 56,
                   "app": 64, "user_sid": 80, "family": 88, "package_sid": 96}
        self.assertEqual(ct.sizeof(wfp._Header), 104)
        self.assertEqual({key: getattr(wfp._Header, key).offset for key in offsets}, offsets)
        self.assertEqual((ct.sizeof(wfp._Event), wfp._Event.type.offset, wfp._Event.detail.offset),
                         (120, 104, 112))
        self.assertEqual((wfp._ClassifyDrop.filter.offset, wfp._ClassifyDrop.layer.offset,
                          wfp._ClassifyDrop.direction.offset, wfp._ClassifyDrop.loopback.offset), (0, 8, 24, 28))
        self.assertEqual((wfp._CapabilityDrop.filter.offset, wfp._CapabilityDrop.loopback.offset), (8, 16))
        self.assertEqual(wfp._REQUIRED_FLAGS, sum((1, 2, 4, 8, 16, 32, 256, 1024)))


class CalibrationProviderTests(unittest.TestCase):
    def test_matching_own_filter_needed_for_each_provider(self):
        for name in ("wfp", "security_5157"):
            good = {"status": "MATCHED", "native_error": None, "matched_filter_id": 403}
            if name == "wfp":
                good["event_type"] = "CLASSIFY_DROP"
            self.assertEqual(_provider(name, good, 403), "MATCHED")
            for updates in ({"matched_filter_id": 404}, {"matched_filter_id": float(403)},
                            {"matched_filter_id": True}, {"native_error": 5}, {"status": "NOT_OBSERVED"}):
                with self.subTest(name=name, updates=updates):
                    self.assertEqual(_provider(name, good | updates, 403), "INVALID")
            self.assertEqual(_provider(name, good | {"matched_filter_id": True}, True), "INVALID")
            missing = dict(good, status="NOT_OBSERVED", matched_filter_id=None)
            if name == "wfp":
                missing["event_type"] = None
                self.assertEqual(_provider(name, good | {"event_type": "CAPABILITY_DROP"}, 403), "INVALID")
            self.assertEqual(_provider(name, missing, 403), "NOT_OBSERVED")
            self.assertEqual(_provider(name, missing | {"status": "UNAVAILABLE", "native_error": 5}, 403),
                             "UNAVAILABLE")
