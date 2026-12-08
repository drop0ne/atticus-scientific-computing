"""Replay an immutable, native Windows calibration record on either platform."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from asc.dev_windows_audit_check import assess_audit_capture


class ArchivedWindowsAudit(unittest.TestCase):
    def test_fixed_filter_and_unforced_receipts_replay_separately(self):
        root = Path(__file__).resolve().parents[1]
        state = json.loads((root / "state/workspace_construction.json").read_bytes())
        pin = state["windows_network_calibration"]["audited_control"]
        body = (root / pin["path"]).read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), pin["sha256_lf"])
        archived = json.loads(body)
        self.assertEqual((archived["head"], archived["job"]), (pin["head"], pin["job"]))
        run = archived["failure_audit_capture"]
        claimed = assess_audit_capture(run)
        self.assertEqual(claimed, run["assessment"])
        self.assertEqual(claimed["status"], "RECORDED")
        for flow in claimed["flows"].values():
            self.assertEqual(flow["control_provider"], "MATCHED")
            self.assertEqual(flow["audit_event"], "NOT_OBSERVED")
            self.assertEqual(flow["verdict"], "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_offline_replay_rechecks_arithmetic_and_resource_observations(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "evidence/construction_001/windows_audit_calibration.json"
        native = json.loads(path.read_bytes())["failure_audit_capture"]
        for field, value in (
            (("output",), {"type": "rational", "numerator": "999", "denominator": "1"}),
            (("request_sha256",), "a"*64), (("worker_request_sha256",), "0"*64),
            (("status",), "UNAVAILABLE"), (("code",), "UNSUPPORTED_PLATFORM"),
            (("checks", "mathematical"), "NOT_RUN"), (("usage", "exit_code"), 1),
            (("usage", "peak_job_memory_bytes"), 134217729), (("usage", "execution_wall_ns"), 1000000001),
            (("usage", "stdout_bytes"), 0), (("usage", "input_bytes"), 4),
            (("limits", "memory_bytes"), 268435456), (("usage", "worker_reaped"), False),
        ):
            with self.subTest(field=field):
                run = deepcopy(native)
                obj = run["arithmetic_worker"]
                for key in field[:-1]:
                    obj = obj[key]
                obj[field[-1]] = value
                self.assertEqual(run["worker_errors"], [])
                assessment = assess_audit_capture(run)
                self.assertEqual(assessment["status"], "INVALID")
                self.assertTrue(assessment["errors"])
