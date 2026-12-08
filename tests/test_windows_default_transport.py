"""Exercise the fixed developer envelope and output edges without simulating OS policy."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from asc import dev_windows_default_worker as worker
from asc import dev_windows_default_fs_child as filesystem_child
from asc import dev_windows_transport as transport
from asc.contracts import ContractError, MAX_REQUEST_BYTES, decode_request
from asc.dev_arithmetic import compute_trusted


class DefaultTransportTests(unittest.TestCase):
    def test_noninherited_numeric_slot_and_native_exceptions_remain_distinct(self):
        env = {"ASC_FS_CANARY_HANDLE": "32", "ASC_FS_CANARY_ID": "1,2,3"}
        with patch.dict(os.environ, env):
            with (patch.object(filesystem_child, "_handle_validity", return_value=(False, 6)),
                  patch.object(filesystem_child, "file_id_for_handle", side_effect=AssertionError)):
                self.assertEqual(filesystem_child._handle_probe(), ("INVALID_HANDLE", 6))
            with patch.object(filesystem_child, "_handle_validity", return_value=(True, 0)):
                for result, expected in ((((1, 2, 3), 0), ("INHERITED", 0)),
                                         (((1, 3, 2), 0), ("DIFFERENT_OBJECT", 0)),
                                         ((None, 0), ("DIFFERENT_OBJECT", 0)),
                                         ((None, 6), ("UNKNOWN", 6)),
                                         ((None, None), ("UNKNOWN", None))):
                    with self.subTest(result=result), patch.object(filesystem_child, "file_id_for_handle", return_value=result):
                        self.assertEqual(filesystem_child._handle_probe(), expected)
                error = OSError()
                error.winerror = 6
                with patch.object(filesystem_child, "file_id_for_handle", side_effect=error):
                    self.assertEqual(filesystem_child._handle_probe(), ("UNKNOWN", 6))

    @unittest.skipUnless(sys.platform == "win32", "native Windows handles required")
    def test_real_canary_closed_slot_and_unrelated_pipe(self):
        import msvcrt
        reader, writer = os.pipe()
        try:
            with tempfile.TemporaryFile() as file:
                handle = msvcrt.get_osfhandle(file.fileno())
                identity, error = filesystem_child.file_id_for_handle(handle)
                self.assertEqual(error, 0)
                with patch.dict(os.environ, {"ASC_FS_CANARY_ID": ",".join(map(str, identity)),
                                             "ASC_FS_CANARY_HANDLE": str(handle)}):
                    self.assertEqual(filesystem_child._handle_probe(), ("INHERITED", 0))
                    os.environ["ASC_FS_CANARY_HANDLE"] = str(msvcrt.get_osfhandle(reader))
                    self.assertEqual(filesystem_child._handle_probe(), ("DIFFERENT_OBJECT", 0))
                    os.close(reader)
                    reader = None
                    self.assertEqual(filesystem_child._handle_probe(), ("INVALID_HANDLE", 6))
        finally:
            if reader is not None:
                os.close(reader)
            os.close(writer)

    def test_failed_guardian_setup_is_timed_without_worker_activity(self):
        from asc.dev_windows_default_lifecycle import Guardian
        wire = transport.transport_request("add")
        guard = Mock(spec=Guardian)
        guard.supervisor_alive.return_value = True
        with (patch.object(worker, "_selected", return_value=True),
              patch.object(worker, "_host_identity", return_value={}),
              patch.object(worker.container, "_WinAPI", side_effect=worker.container._Unavailable("TEST_SETUP")),
              patch.object(worker.time, "monotonic_ns", side_effect=[2, 5, 11, 13, 21])):
            row = worker._run_guarded_default(wire, "arithmetic", guard)
        self.assertEqual(row["code"], "TEST_SETUP")
        usage = row["usage"]
        self.assertEqual((usage["setup_wall_ns"], usage["cleanup_wall_ns"], usage["guardian_trial_wall_ns"]), (6, 8, 19))
        for key in ("execution_wall_ns", "evidence_collection_wall_ns", "supervisor_replay_wall_ns", "worker_pid"):
            self.assertIsNone(usage[key])

    def test_require_each_native_root_gone_and_fail_closed_on_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            present = Path(folder)
            absent = present / "removed"
            self.assertTrue(worker._roots_removed((absent,)))
            self.assertFalse(worker._roots_removed((absent, present)))
            self.assertFalse(worker._roots_removed(()))
            inaccessible = Mock()
            inaccessible.lstat.side_effect = PermissionError
            self.assertFalse(worker._roots_removed((inaccessible,)))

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
