"""Replay an immutable, native Windows calibration record on either platform."""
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
