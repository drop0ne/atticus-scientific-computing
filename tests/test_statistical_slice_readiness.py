"""Scoped state transitions bound to the original synthetic statistics and measurement receipts."""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from asc.numerical_arrays import binding
from tools.validate_state import FOUNDATION_SLICE, MEASUREMENT_SLICE, validate_resumption

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path("evidence/interface_statistics_001")


class SliceReadinessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copytree(ROOT/"state", self.root/"state")
        self.archive = self.root/ARCHIVE
        self.archive.mkdir(parents=True)
        for filename in ("manifest.json", "statistics.json", "synthetic_measurement.json"):
            shutil.copyfile(ROOT/ARCHIVE/filename, self.archive/filename)
        (self.root/"trials").mkdir()
        for name in ("statistical_foundations_v1.json", "synthetic_measurement_v1.json"):
            shutil.copyfile(ROOT/"trials"/name, self.root/"trials"/name)
        self.record = self.load("resumption")
        self.construction = self.load("workspace_construction")
        self.packets = {p["id"]:p for p in self.record["packets"]}

    def load(self, name):
        return json.loads((self.root/"state"/(name+".json")).read_bytes())

    def check(self):
        (self.root/"state/resumption.json").write_text(json.dumps(self.record))
        (self.root/"state/workspace_construction.json").write_text(json.dumps(self.construction))
        return validate_resumption(self.root, self.load("development"), self.load("tasks")["tasks"])

    def test_valid_state_copy_with_only_required_original_evidence(self):
        self.assertEqual(self.check(), len(self.packets))
        for name in ("ASC-WP-012A", "ASC-WP-013A"):
            self.assertEqual(self.packets[name]["status"], "READY")
        self.assertEqual(len(self.record["accepted_slices"]), 2)

    def test_no_shortcut_for_unrelated_dependent_packet(self):
        consumer = self.packets["ASC-WP-008A"]
        consumer["status"] = "READY"
        with self.assertRaisesRegex(ValueError, "unfinished prerequisite"):
            self.check()
        consumer["prerequisite_slices"] = {"ASC-WP-011A":FOUNDATION_SLICE}
        with self.assertRaisesRegex(ValueError, "Unregistered packet"):
            self.check()

    def test_release_gate_edges_cannot_be_erased(self):
        self.packets["ASC-WP-009A"].update(status="READY", depends_on=[])
        with self.assertRaisesRegex(ValueError, "release prerequisites"):
            self.check()

    def test_ready_packet_cannot_remove_or_relabel_a_dependency(self):
        consumer = self.packets["ASC-WP-013A"]
        consumer["depends_on"].pop()
        with self.assertRaisesRegex(ValueError, "dependency graph"):
            self.check()
        consumer["depends_on"].append("ASC-WP-012A")
        consumer["prerequisite_slices"]["ASC-WP-012A"] = FOUNDATION_SLICE
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.check()

    def test_empirical_or_full_packet_conclusions_rejected(self):
        consumer = self.packets["ASC-WP-012A"]
        consumer["ready_scope"] = "EMPIRICAL_MEASUREMENT"
        with self.assertRaisesRegex(ValueError, "exceeds"):
            self.check()
        consumer["ready_scope"] = "FIXED_SYNTHETIC_MEASUREMENT"
        self.packets["ASC-WP-011A"]["status"] = "DONE"
        with self.assertRaisesRegex(ValueError, "broad packet"):
            self.check()

    def test_missing_receipt_and_unaccepted_slice(self):
        original = self.record["accepted_slices"].pop(MEASUREMENT_SLICE)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.check()
        self.record["accepted_slices"][MEASUREMENT_SLICE] = original
        (self.archive/"statistics.json").unlink()
        with self.assertRaisesRegex(ValueError, "Missing slice evidence"):
            self.check()

    def rebind(self, name, data):
        raw = json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
        (self.archive/name).write_bytes(raw)
        return {"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}

    def mutate_receipt(self, defect):
        # Recompute the manifest, registry and outer result digest so the semantic
        # check (source, fixture, label, admission or stream) must catch the defect.
        manifest = json.loads((self.archive/"manifest.json").read_bytes())
        stats, measurement = [json.loads((self.archive/name).read_bytes()) for name in
                              ("statistics.json","synthetic_measurement.json")]
        defect(stats,measurement)
        stats["result_sha256"] = binding(stats["result"])
        stats["process"]["terminal"]["result_sha256"] = stats["result_sha256"]
        first = self.rebind("statistics.json", stats)
        measurement["statistics_receipt_sha256"] = first["sha256"]
        second = self.rebind("synthetic_measurement.json", measurement)
        manifest["captures"].update({"statistics.json":first,"synthetic_measurement.json":second})
        anchor = self.rebind("manifest.json", manifest)
        self.construction["interface_statistics"]["evidence"].update(anchor)
        for name, receipt in ((FOUNDATION_SLICE,first), (MEASUREMENT_SLICE,second)):
            self.record["accepted_slices"][name].update(manifest_sha256=anchor["sha256"],receipt_sha256=receipt["sha256"])

    def test_rehashed_wrong_producer(self):
        self.mutate_receipt(lambda stats,measurement: measurement.update(statistics_revision="0"*40))
        with self.assertRaisesRegex(ValueError, "measurement slice"):
            self.check()

    def test_rehashed_scientific_label(self):
        self.mutate_receipt(lambda stats,measurement: stats["result"].update(scope="EMPIRICAL_OBSERVATIONS"))
        with self.assertRaisesRegex(ValueError, "foundations evidence"):
            self.check()

    def test_rehashed_wrong_downstream_sample(self):
        self.mutate_receipt(lambda stats,measurement: measurement["uniforms"].reverse())
        with self.assertRaisesRegex(ValueError, "different statistics sample"):
            self.check()

    def test_rehashed_production_claim(self):
        self.mutate_receipt(lambda stats,measurement: measurement.update(production_enabled=True))
        with self.assertRaisesRegex(ValueError, "measurement slice"):
            self.check()


    def test_rehashed_negative_leading_eigenvalue(self):
        self.mutate_receipt(lambda stats, score: score["measurement"].update(eigenvalue=-12.5))
        with self.assertRaisesRegex(ValueError, "training-only covariance"):
            self.check()

    def test_rehashed_sample_vector_even_with_downstream_identity_rebound(self):
        def corrupt(stats, score):
            chunk = stats["result"]["sampling"]["chunks"][0]
            chunk["samples"]["values"][0] = 0.125
            chunk["sha256"] = binding(chunk["samples"])
            score["uniforms"][0] = 0.125
            score["chunk_sha256"] = chunk["sha256"]
        self.mutate_receipt(corrupt)
        with self.assertRaisesRegex(ValueError, "Philox sample identity"):
            self.check()

    def test_rehashed_adapter_event(self):
        def corrupt(stats, score):
            event = score["adapter"]["events"][0]
            event["state"] *= -1
        self.mutate_receipt(corrupt)
        with self.assertRaisesRegex(ValueError, "directed probabilities or event order"):
            self.check()

    def test_altered_local_scoring_key(self):
        path = self.root/"trials/synthetic_measurement_v1.json"
        values = json.loads(path.read_bytes())
        values["train"][0][0] = 1
        path.write_text(json.dumps(values))
        with self.assertRaisesRegex(ValueError, "slice replay fixture"):
            self.check()
