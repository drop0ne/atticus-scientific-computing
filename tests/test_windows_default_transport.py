"""Exercise the fixed developer envelope and output edges without simulating OS policy."""
import hashlib
import json
import sys
import unittest
from unittest.mock import patch

from asc import dev_windows_default_worker as worker
from asc import dev_windows_transport as transport
from asc.contracts import ContractError, MAX_REQUEST_BYTES, decode_request
from asc.dev_arithmetic import compute_trusted


class DefaultTransportTests(unittest.TestCase):
    def test_boundary_uses_observed_stderr_and_rejects_unknown_prefix(self):
        image = "staged-python.exe"
        for mode, total in (("output-at-limit", 65536), ("output-over-limit", 65537)):
            for prefix in (b"", b"Failed to find real location of staged-python.exe\r\n"):
                diagnostic = prefix + transport._BOUNDARY_GATE
                with self.subTest(mode=mode, prefix_length=len(prefix)):
                    offer = transport._boundary_offer(mode, diagnostic, image, 65536)
                    self.assertEqual(offer["stdout_budget"] + len(diagnostic), total)
                    self.assertEqual(offer["target_bytes"], total)
                    self.assertEqual(offer["stderr_at_gate"], len(diagnostic))
            for diagnostic in (b"", b"unexpected\n" + transport._BOUNDARY_GATE):
                with self.assertRaises(ContractError):
                    transport._boundary_offer(mode, diagnostic, image, 65536)

    def test_seven_fixtures_and_maximum_input_bind_exact_wire(self):
        with patch.object(sys, "platform", "unavailable"), patch(
                "asc.dev_windows_default_lifecycle.supervise_default_trial", side_effect=AssertionError):
            for case in transport.CASES:
                payload = transport.transport_request(case)
                for wire in (payload, payload + b" " * (MAX_REQUEST_BYTES - len(payload))):
                    with self.subTest(case=case, size=len(wire)):
                        row = worker.run_default_profile_trial(wire, disposable_runner=True)
                        self.assertEqual(row["request_sha256"], hashlib.sha256(wire).hexdigest())
                        self.assertEqual((row["case"], row["code"]), (case, "UNSUPPORTED_PLATFORM"))
                        self.assertIsNone(row["usage"]["worker_pid"])
                        self.assertIsNone(row["worker_request_sha256"])
                        self.assertEqual(row["admission"], "HOLD")
            for wire in (b"{}", b" " * (MAX_REQUEST_BYTES + 1),
                         transport.transport_request("gcd").replace(b"math.integer.gcd", b"math.integer.abs")):
                with self.assertRaises(ContractError):
                    worker.run_default_profile_trial(wire)
            for mode in ("output-at-limit", "output-over-limit", "memory", "flood", "wait"):
                with self.assertRaises(ContractError):
                    worker.run_default_profile_trial(transport.transport_request("add") + b" ", workload=mode)

    def test_exact_child_digest_and_independent_math_precede_policy_release(self):
        def frame(reply):
            encoded = json.dumps(reply).encode("utf-8")
            return b"ASC1" + len(encoded).to_bytes(4, "little") + encoded

        for case in transport.CASES:
            with self.subTest(case=case):
                payload = transport.transport_request(case) + b"\n"
                row = worker._record(payload, case, "arithmetic")
                code = {"division_zero": "INVALID_OPERATION", "overflow": "OUTPUT_LIMIT_EXCEEDED"}.get(case)
                reply = {"request_sha256": hashlib.sha256(payload).hexdigest(), "code": code,
                         "output": None if code else compute_trusted(payload), "controls": {"network": {}, "filesystem": {}}}
                req = decode_request(payload)
                for wire in (frame(reply | {"request_sha256": "0" * 64}), frame(reply) + b"\0"):
                    with self.assertRaises(ContractError):
                        worker._checked_reply(wire, row, req)
                self.assertEqual(worker._checked_reply(frame(reply), row, req), reply["controls"])
                self.assertEqual(row["observations"]["candidate_math"]["worker_request_sha256"], reply["request_sha256"])
                self.assertIsNone(row["output"])
                self.assertIsNone(row["worker_request_sha256"])
                if not code:
                    wrong = {"type": "integer", "value": "100000000"}
                    with self.assertRaises(ContractError):
                        worker._checked_reply(frame(reply | {"output": wrong}), row, req)

    def test_a_claimed_success_without_lifecycle_or_domains_releases_nothing(self):
        wire = transport.transport_request("add")
        row = worker._record(wire, "add", "arithmetic")
        row.update(status="SUCCESS", profile_status="PASS", output=compute_trusted(wire),
                   worker_request_sha256=row["request_sha256"])
        with patch.object(worker, "_selected", return_value=True), patch(
                "asc.dev_windows_default_lifecycle.supervise_default_trial", return_value=row):
            result = worker.run_default_profile_trial(wire, disposable_runner=True)
        self.assertEqual((result["status"], result["code"]), ("ERROR", "DEFAULT_PROFILE_REPLAY_FAILED"))
        self.assertIsNone(result["worker_request_sha256"])
        self.assertIsNone(result["output"])


if __name__ == "__main__":
    unittest.main()
