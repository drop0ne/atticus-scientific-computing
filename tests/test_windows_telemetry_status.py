"""Read-only telemetry snapshot ABI and unknown/disabled semantics."""
import ctypes as ct
from unittest import TestCase, mock

from asc import dev_windows_telemetry_status as status
from asc.dev_windows_wfp import _Union, _Value


def _write_pointer(output, address):
    ct.cast(output, ct.POINTER(ct.c_void_p))[0] = address


class TelemetryStatusTests(TestCase):
    def test_query_exact_options_and_one_subcategory(self):
        wfp, audit = mock.Mock(), mock.Mock()
        options = [_Value(3, _Union(uint32=1)), _Value(3, _Union(uint32=4))]
        policy = status._AuditPolicy(subcategory=status._GUID.from_buffer_copy(status._CONNECTION), flags=2)

        def open_engine(host, auth, identity, session, output):
            self.assertEqual((host, auth, identity, session), (None, 10, None, None))
            _write_pointer(output, 33)
            return 0

        def get_option(engine, option, output):
            self.assertEqual(engine.value, 33)
            _write_pointer(output, ct.addressof(options[option]))
            return 0

        def query_policy(guid, count, output):
            self.assertEqual(ct.string_at(guid, 16), status._CONNECTION)
            self.assertEqual(count, 1)
            _write_pointer(output, ct.addressof(policy))
            return 1

        wfp.FwpmEngineOpen0.side_effect = open_engine
        wfp.FwpmEngineGetOption0.side_effect = get_option
        wfp.FwpmEngineClose0.return_value = 0
        audit.AuditQuerySystemPolicy.side_effect = query_policy
        with mock.patch.object(status.sys, "platform", "win32"), \
                mock.patch.object(ct, "WinDLL", create=True, side_effect=[wfp, audit]):
            row = status.observe_telemetry_readiness()
        self.assertEqual([c.args[1] for c in wfp.FwpmEngineGetOption0.call_args_list], [0, 1])
        self.assertIs(row["wfp"]["collection_enabled"], True)
        self.assertEqual(row["wfp"]["match_any_keywords"], {"native_status": 0, "value_type": 3, "value": 4})
        self.assertIs(row["wfp"]["capability_drop_keyword"], True)
        self.assertEqual(row["wfp"]["close_status"], 0)
        self.assertEqual(wfp.FwpmFreeMemory0.call_count, 2)
        self.assertIs(row["filtering_platform_connection"]["failure_auditing_enabled"], True)
        audit.AuditFree.assert_called_once()
        self.assertEqual(audit.AuditFree.call_args.args[0].value, ct.addressof(policy))

    def test_unknown_flags_guid_mismatch_and_explicit_no_failure(self):
        audit = mock.Mock()
        for matched, bits, expected in ((True, 0, None), (True, 4, False), (True, 1, False),
                                        (True, 3, True), (True, 6, None), (False, 3, None)):
            with self.subTest(matched=matched, bits=bits):
                guid = status._CONNECTION if matched else bytes(16)
                policy = status._AuditPolicy(subcategory=status._GUID.from_buffer_copy(guid), flags=bits)

                def query_policy(guid, count, output):
                    _write_pointer(output, ct.addressof(policy))
                    return 1

                audit.AuditQuerySystemPolicy.side_effect = query_policy
                with mock.patch.object(status.sys, "platform", "win32"), \
                        mock.patch.object(ct, "WinDLL", create=True, side_effect=[OSError(), audit]):
                    row = status.observe_telemetry_readiness()
                self.assertIs(row["filtering_platform_connection"]["failure_auditing_enabled"], expected)
                self.assertEqual(row["filtering_platform_connection"]["auditing_information"],
                                 bits if matched else None)
                self.assertEqual(row["wfp"]["api_error"], "API_UNAVAILABLE")

    def test_native_errors_and_unexpected_value_types(self):
        wfp, audit = mock.Mock(), mock.Mock()
        wfp.FwpmEngineOpen0.return_value = 5
        audit.AuditQuerySystemPolicy.return_value = 0
        with mock.patch.object(status.sys, "platform", "win32"), \
                mock.patch.object(ct, "WinDLL", create=True, side_effect=[wfp, audit]), \
                mock.patch.object(ct, "get_last_error", create=True, return_value=1314):
            row = status.observe_telemetry_readiness()
        self.assertEqual(row["wfp"]["open_status"], 5)
        self.assertIsNone(row["wfp"]["collection_enabled"])
        self.assertEqual(row["filtering_platform_connection"]["native_status"], 1314)
        self.assertIsNone(row["filtering_platform_connection"]["failure_auditing_enabled"])
        wfp.FwpmEngineGetOption0.assert_not_called()
        audit.AuditFree.assert_not_called()
        raw = _Value(1, _Union(uint8=1))

        def get_option(engine, option, output):
            _write_pointer(output, ct.addressof(raw))
            return 0

        wfp.FwpmEngineGetOption0.side_effect = get_option
        self.assertEqual(status._query_option(wfp, None, 0), {"native_status": 0, "value_type": 1, "value": None})
        wfp.FwpmFreeMemory0.assert_called_once()
        wfp.FwpmEngineGetOption0.side_effect = None
        wfp.FwpmEngineGetOption0.return_value = 87
        self.assertEqual(status._query_option(wfp, None, 1), {"native_status": 87, "value_type": None, "value": None})

    def test_non_windows_does_not_open_native_libraries(self):
        with mock.patch.object(status.sys, "platform", "linux"), \
                mock.patch.object(ct, "WinDLL", create=True) as loader:
            row = status.observe_telemetry_readiness()
        self.assertTrue(row["read_only"])
        self.assertIsNone(row["wfp"]["open_status"])
        self.assertIsNone(row["filtering_platform_connection"]["failure_auditing_enabled"])
        loader.assert_not_called()
