"""Recover the integer-exact public native receipts without changing their archived bytes."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from asc.dev_windows_audit_check import assess_audit_capture


class NativeIntegerReadback(unittest.TestCase):
    def test_reconstruct_native_integers_and_replay_audit(self):
        root = Path(__file__).resolve().parents[1]
        state = json.loads((root / "state/workspace_construction.json").read_bytes())
        policy = state["windows_network_calibration"]
        for name in ("native_integer_readback", "r26_postmerge"):
            pin = policy[name]
            normalized = (root / pin["path"]).read_text(encoding="utf-8").encode()
            self.assertEqual(sha256(normalized).hexdigest(), pin["sha256_lf"])
        manifest = root / policy["native_integer_readback"]["path"]
        for row in json.loads(manifest.read_bytes())["rows"]:
            with self.subTest(file=row["file"]):
                original = (manifest.parent / row["file"]).read_text(encoding="utf-8").encode()
                self.assertEqual(sha256(original).hexdigest(), row["original_lf_sha256"])
                data = json.loads(original)
                for edit in row["corrections"]:
                    parent = data
                    for key in edit["path"][:-1]:
                        parent = parent[key]
                    key = edit["path"][-1]
                    self.assertEqual(str(parent[key]), edit["archived_decimal"])
                    parent[key] = int(edit["native_decimal"])
                exact = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
                self.assertEqual(sha256(exact).hexdigest(), row["canonical_corrected_sha256"])
                if "failure_audit_capture" in data:
                    capture = data["failure_audit_capture"]
                    self.assertEqual(assess_audit_capture(capture), capture["assessment"])
