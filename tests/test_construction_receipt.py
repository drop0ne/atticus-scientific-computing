"""Check integrity and byte attribution of the archived fixed Linux receipt."""
import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ConstructionReceiptTests(unittest.TestCase):
    def test_historical_sample_and_request_digests(self):
        phases = json.loads((ROOT / "state/workspace_construction.json").read_text(encoding="utf-8"))["phases"]
        evidence = next(p["evidence"] for p in phases if p["id"] == "C001-C")
        # Hash the LF Git blob, including on checkouts with CRLF conversion.
        raw = (ROOT / evidence["local_measured_receipt"]).read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(raw.encode("utf-8")).hexdigest(), evidence["local_receipt_sha256"])
        sample = json.loads(raw)
        self.assertEqual(len(sample["examples"]), 4)
        self.assertEqual({p["probe"] for p in sample["probes"]},
                         {"io", "descendant", "environment", "memory", "flood", "timeout", "cancel"})
        for case in sample["examples"] + sample["probes"]:
            with self.subTest(case=case.get("probe", case.get("capability_id"))):
                digest = hashlib.sha256(case["request_utf8"].encode("utf-8")).hexdigest()
                self.assertEqual(case["request_sha256"], digest)
                confirmed = case.get("probe") not in {"timeout", "flood", "cancel"}
                self.assertEqual(case["worker_request_sha256"], digest if confirmed else None)
                self.assertEqual(case["criterion_status"], "PASS")
