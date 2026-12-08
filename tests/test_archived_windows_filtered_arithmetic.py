"""Replay the retained, deliberately filtered AppContainer addition on any host."""
import hashlib
import json
from pathlib import Path
import unittest

from asc.dev_windows_filtered_check import assess_filtered_trial


class ArchivedFilteredArithmeticTests(unittest.TestCase):
    def test_native_worker_filter_ids_result_and_cleanup(self):
        root = Path(__file__).resolve().parents[1]
        construction = json.loads((root / "state/workspace_construction.json").read_bytes())
        pin = construction["windows_network_calibration"]["filtered_arithmetic"]
        self.assertEqual(pin["path"], "evidence/construction_001/windows_filtered_arithmetic.json")
        artifact = (root / pin["path"]).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(artifact).hexdigest(), pin["sha256_lf"])
        archived = json.loads(artifact)
        source, report = archived["source"], archived["report"]
        native = ("1590b928e762e49d9c0d769fcc35dee6cb44f550", 47990880152, 147222563618)
        self.assertEqual((source["commit"], source["workflow_run"], source["job"]), native)
        self.assertEqual((pin["head"], pin["workflow_run"], pin["job"]), native)
        self.assertEqual(report["checkout_revision"], source["commit"])
        native_line = json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.assertEqual(hashlib.sha256(native_line).hexdigest(), source["hosted_report_line_sha256"])

        trial = report["trial"]
        replay = assess_filtered_trial(trial)
        self.assertEqual(replay, report["assessment"])
        self.assertEqual((pin["assessment"], replay["status"], replay["errors"]),
                         ("VERIFIED_FILTERED_WORKER", "VERIFIED_FILTERED_WORKER", []))
        self.assertEqual(replay["general_network_enforcement"], "HOLD")
        for flag in ("general_windows_dispatch", "production_enabled", "untrusted_execution"):
            self.assertIs(pin[flag], False)
        worker = trial["arithmetic_worker"]
        self.assertEqual(worker["output"], {"type": "rational", "numerator": "1", "denominator": "6"})
        digest = "c7a1e40ff02b16c527691fd95273e248978fb541cafc153333d1f4e2b5b44d49"
        self.assertEqual((pin["request_sha256"], worker["request_sha256"], worker["worker_request_sha256"]),
                         (digest, digest, digest))
        policy = worker["filter_control"]
        for name, identifier in (("tcp", 76644), ("udp", 76645)):
            with self.subTest(protocol=name):
                row = replay["flows"][name]
                self.assertEqual((row["filter_id"], row["security_5157"], row["verdict"]),
                                 (identifier, "MATCHED", "FILTER_ID_5157_VERIFIED"))
                self.assertEqual(pin["flows"][name]["filter_id"], identifier)
                self.assertEqual(policy["filters"][name]["filter_id"], identifier)
                self.assertIs(policy["filters"][name]["removal_verified"], True)
        for observed in (pin["filter_removal_verified"], pin["worker_cleanup_verified"], policy["cleanup_verified"],
                         worker["cleanup_completed"], worker["usage"]["worker_reaped"], trial["sensor"]["cleanup_verified"]):
            self.assertIs(observed, True)
        self.assertEqual(pin["audit_restoration"], replay["restoration"])
        self.assertTrue(all(value is True for value in replay["restoration"].values()))
