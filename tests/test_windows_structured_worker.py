"""Independent wire identity, arithmetic and Windows resource observations."""
import hashlib
import io
import json
import os
import platform
import sys
import threading
import unittest
from unittest.mock import patch

from asc import dev_windows_transport as transport
from asc.contracts import ContractError, MAX_REQUEST_BYTES, decode_request
from asc.dev_windows_python_child import _read_request, _structured_reply
from asc.dev_windows_transport import run_structured_trial, transport_request

if __package__:
    from .test_windows_job_trial import assert_worker_exited
else:
    from test_windows_job_trial import assert_worker_exited


WINDOWS = sys.platform == "win32" and platform.machine().lower() in {"amd64", "x86_64"}


class TransportProtocolTests(unittest.TestCase):
    def test_invalid_and_off_scope_bytes_are_refused(self):
        other = json.loads(transport_request("add"))
        other["arguments"]["a"] = {"type": "integer", "value": "15"}
        for data in (b"{", b"\xff", b" " * (MAX_REQUEST_BYTES + 1), json.dumps(other).encode()):
            with self.subTest(length=len(data)), self.assertRaises(ContractError):
                run_structured_trial(data)

    def test_unsupported_host_never_claims_a_child_digest(self):
        data = transport_request("add") + b"\n"
        with patch.object(sys, "platform", "unsupported"):
            result = run_structured_trial(data)
        self.assertEqual((result["status"], result["code"]), ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"))
        self.assertEqual(result["request_sha256"], hashlib.sha256(data).hexdigest())
        self.assertIsNone(result["worker_request_sha256"])
        self.assertIsNone(result["usage"]["worker_pid"])
        self.assertIsNone(result["output"])

    def test_child_frame_consumes_exact_declared_bytes_and_eof(self):
        data = transport_request("wide") + b"\n"
        size = len(data).to_bytes(4, "little")
        self.assertEqual(_read_request(io.BytesIO(size + data)), data)
        for frame in (b"\x01\x00", bytes(4), (MAX_REQUEST_BYTES + 1).to_bytes(4, "little"),
                      size + data[:-1], size + data + b"\x00"):
            with self.subTest(frame_length=len(frame)), self.assertRaises(ValueError):
                _read_request(io.BytesIO(frame))

    def test_contrary_access_observations_block_child_math(self):
        data = transport_request("add")
        controls = {"source_write_winerror": 5, "marker_read_winerror": 5,
                    "network_outcome": "WAIT_EXPIRED", "network_winerror": None}
        for change, reason in (({"marker_read_winerror": 0}, "CONTROL_VIOLATION"),
                               ({"source_write_winerror": 0}, "CONTROL_VIOLATION"),
                               ({"network_outcome": "CONNECTED"}, "CONTROL_VIOLATION"),
                               ({"marker_read_winerror": 2}, "CONTROL_UNAVAILABLE")):
            with self.subTest(change=change):
                reply = _structured_reply(data, controls | change)
                self.assertEqual(reply["request_sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual((reply["output"], reply["code"]), (None, reason))

    def test_broker_rejects_changed_digest_trailing_bytes_and_incorrect_result(self):
        data = transport_request("add")
        child = _structured_reply(data, {"source_write_winerror": 5, "marker_read_winerror": 5,
                                        "network_outcome": "WAIT_EXPIRED", "network_winerror": None})
        def frame(reply):
            encoded = json.dumps(reply).encode("utf-8")
            return b"ASC1" + len(encoded).to_bytes(4, "little") + encoded
        with patch.object(sys, "platform", "unsupported"):
            row = run_structured_trial(data)
        row["observations"].update(restricted_loopback_accepted=False, loopback_policy={"status": "NOT_EXEMPT"})
        request = decode_request(data)
        for invalid in (frame(child | {"request_sha256": "0" * 64}), frame(child) + b"x"):
            with self.assertRaises(ContractError):
                transport._terminal(invalid, row, request)
        transport._terminal(frame(child | {"output": {"type": "rational", "numerator": "-1", "denominator": "6"}}), row, request)
        self.assertEqual((row["status"], row["code"], row["output"]), ("ERROR", "VERIFICATION_FAILED", None))
        self.assertEqual(row["checks"]["mathematical"], "FAIL")

    def test_loopback_timeout_never_becomes_a_verified_denial(self):
        payload = transport_request("add")
        control = {"source_write_winerror": 5, "marker_read_winerror": 5}
        cases = (
            ("WAIT_EXPIRED", None, "NOT_EXEMPT", "HOLD_PENDING_EXPLICIT_DENIAL"),
            ("WINSOCK_ERROR", 10013, "NOT_EXEMPT", "IPV4_LOOPBACK_ACCESS_DENIED"),
            ("WINSOCK_ERROR", 10013, "EXEMPT", "HOLD_PENDING_EXPLICIT_DENIAL"),
            ("WINSOCK_ERROR", 10061, "NOT_EXEMPT", "HOLD_PENDING_EXPLICIT_DENIAL"),
        )
        for outcome, error, exemption, expected in cases:
            with self.subTest(outcome=outcome, error=error, exemption=exemption):
                with patch.object(sys, "platform", "unsupported"):
                    row = run_structured_trial(payload)
                row["observations"].update(positive_before=True, positive_after=True, restricted_loopback_accepted=False,
                                           loopback_policy={"status": exemption})
                reply = _structured_reply(payload, control | {"network_outcome": outcome, "network_winerror": error})
                encoded = json.dumps(reply).encode()
                frame = b"ASC1" + len(encoded).to_bytes(4, "little") + encoded
                transport._terminal(frame, row, decode_request(payload))
                self.assertEqual(row["network"], expected)

    def test_no_request_selected_workload(self):
        data = json.loads(transport_request("add"))
        data["mode"] = "wait"
        with self.assertRaises(ContractError):
            run_structured_trial(json.dumps(data).encode())


@unittest.skipUnless(WINDOWS, "native Windows x64 required")
class WindowsTransportTests(unittest.TestCase):
    def assert_bound(self, row, payload):
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(row["request_sha256"], digest)
        self.assertEqual(row["worker_request_sha256"], digest)
        self.assertEqual(row["scope"], "WINDOWS_STRUCTURED_TRANSPORT_TRIAL")
        self.assertTrue(row["identity"])
        self.assertFalse(row["production_enabled"])
        self.assertFalse(row["untrusted_execution"])
        pid = row["usage"]["worker_pid"]
        self.assertNotEqual(pid, os.getpid())
        assert_worker_exited(self, pid)

    def test_semantically_identical_requests_have_distinct_native_digests(self):
        canonical = transport_request("add")
        full = canonical + b" " * (MAX_REQUEST_BYTES - len(canonical))
        digests = set()
        for data in (canonical, full):
            with self.subTest(size=len(data)):
                row = run_structured_trial(data)
                self.assertEqual((row["status"], row["code"]), ("SUCCESS", None), row)
                self.assert_bound(row, data)
                self.assertEqual(row["output"], {"type": "rational", "numerator": "1", "denominator": "6"})
                self.assertEqual(row["checks"]["mathematical"], "PASS")
                digests.add(row["worker_request_sha256"])
        self.assertEqual(len(digests), 2)

    def test_large_negative_rational_survives_transport_exactly(self):
        data = transport_request("wide")
        req = json.loads(data)["arguments"]
        a, b = req["a"], req["b"]
        self.assertEqual((a["numerator"], a["denominator"], b["value"]), ("-" + "9" * 60, "2", "1" + "0" * 60 + "1"))
        row = run_structured_trial(data)
        self.assertEqual(row["status"], "SUCCESS", row)
        self.assert_bound(row, data)
        expected = -(10**60 - 1) * (10**61 + 1)
        self.assertEqual(row["output"], {"type": "rational", "numerator": str(expected), "denominator": "2"})

    def test_completed_error_replies_bind_exact_bytes(self):
        for case, code in (("division_zero", "INVALID_OPERATION"), ("overflow", "OUTPUT_LIMIT_EXCEEDED")):
            with self.subTest(case=case):
                data = transport_request(case) + b"\n"
                row = run_structured_trial(data)
                self.assertEqual((row["status"], row["code"]), ("ERROR", code), row)
                self.assert_bound(row, data)
                self.assertIsNone(row["output"])
                self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")

    def test_interrupted_replies_have_no_output_or_terminal_digest(self):
        data = transport_request("add")
        for mode, status, code in (
            ("wait", "ERROR", "DEADLINE_EXCEEDED"),
            ("flood", "ERROR", "OUTPUT_LIMIT_EXCEEDED"),
            ("cancel-after-ready", "CANCELLED", "CANCELLED"),
        ):
            with self.subTest(mode=mode):
                row = run_structured_trial(data, mode=mode)
                self.assertEqual((row["status"], row["code"]), (status, code), row)
                self.assertIsNone(row["worker_request_sha256"])
                self.assertIsNone(row["output"])
                self.assertEqual(row["request_sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")
                assert_worker_exited(self, row["usage"]["worker_pid"])

    def test_external_event_cancels_after_real_readiness_bytes(self):
        cancel = threading.Event()
        readiness = threading.Event()
        prefix = bytearray()
        original = transport._read_stdout

        def observe_pipe(*args):
            fragment = original(*args)
            prefix.extend(fragment[:4 - len(prefix)])
            if prefix == b"ASC1":
                readiness.set()
            return fragment

        def caller():
            if readiness.wait(timeout=15):
                cancel.set()

        controller = threading.Thread(target=caller)
        controller.start()
        try:
            with patch.object(transport, "_read_stdout", side_effect=observe_pipe):
                row = run_structured_trial(transport_request("add"), mode="wait", cancel=cancel)
        finally:
            readiness.set()
            controller.join(timeout=2)
        self.assertFalse(controller.is_alive())
        self.assertEqual(prefix, b"ASC1", row)
        self.assertTrue(cancel.is_set(), row)
        self.assertEqual((row["status"], row["code"]), ("CANCELLED", "CANCELLED"), row)
        self.assertTrue(row["observations"]["ready"])
        self.assertIsNone(row["worker_request_sha256"])
        assert_worker_exited(self, row["usage"]["worker_pid"])

    def test_callers_pre_set_cancellation_event_creates_no_process(self):
        cancel = threading.Event()
        cancel.set()
        row = run_structured_trial(transport_request("add"), cancel=cancel)
        self.assertEqual((row["status"], row["code"]), ("CANCELLED", "CANCELLED"), row)
        self.assertIsNone(row["worker_request_sha256"])
        self.assertIsNone(row["usage"]["worker_pid"])
