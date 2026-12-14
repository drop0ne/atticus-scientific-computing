"""Regressions for frozen historical source maps, capture formats and S2 route validation."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from tools import numerical_cycle as cycle
from tools import validate_state as state

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = (
    ("ASC-NATIVE-TRIAL-1", cycle.R35_FILES, 8, "2a3b6012600a6285e59637ba7bc39d317cac2fb1424bae872f0fa2c8ddf2b906"),
    ("ASC-NATIVE-TRIAL-2", cycle.R36_FILES, 16, "a33f2349055cdd5532384a174b8e80f9ac643318fb0375d75ad8a9f67c49d31f"),
    ("ASC-NATIVE-TRIAL-3", cycle.R37_FILES, 28, "9409253e107cccb7461e3c9981a2884c35a27fb11611ada960f71ecf8207938d"),
    ("ASC-NATIVE-TRIAL-4", cycle.R38_FILES, 37, "ca400f86c57189cf631fe596117aa8ae675ca6d59062e2b173eb1c918e2c804b"),
    ("ASC-NATIVE-TRIAL-5", cycle.R39_FILES, 63, "91e954394dda6da9b497f812dee11704e8f9bf443e830243ac73ce24af59e6df"),
)


class ScientificMigrationTests(unittest.TestCase):
    def test_r40_cycle_order_and_frozen_r39_input_contract(self):
        contract = json.loads((ROOT / "state/component_native_archive_contract.json").read_bytes())
        self.assertEqual(list(cycle.OPERATIONS), contract["cycle_operations"])
        self.assertEqual([*cycle.FILES, "manifest.json"], contract["science_files_in_cycle_order"])
        self.assertEqual(len(set(cycle.OPERATIONS)), 100)
        names = json.dumps(sorted((*cycle.R39_FILES, "manifest.json")), separators=(",", ":")).encode("ascii")
        self.assertEqual(hashlib.sha256(names).hexdigest(),
                         "bebf73e8766f37a9cffaa4ad3a2d08103227509fe5de2853cb7661c2035878cf")

    def test_source_and_capture_versions_remain_distinct(self):
        for _, files, count, _ in HISTORICAL:
            self.assertEqual(len(set(files)) + 1, count)
        self.assertEqual(len(set(cycle.FILES)) + 1, 105)
        self.assertTrue(set(cycle.R38_FILES) < set(cycle.R39_FILES) < set(cycle.FILES))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "manifest.json").write_text(json.dumps({"schema": "ASC-NUMERICAL-CYCLE-5"}))
            with self.assertRaisesRegex(ValueError, "label"):
                cycle.emit(path, cycle="R39")

    @unittest.skipUnless(sys.platform == "linux", "Linux native envelope source maps")
    def test_historical_selector_maps_equal_independent_preparation_digests(self):
        from tools.run_native_science import SCHEMA_OPERATIONS, input_paths
        for schema, _, _, anchor in HISTORICAL:
            with self.subTest(schema=schema):
                paths = {op: sorted(input_paths(op, schema)) for op in SCHEMA_OPERATIONS[schema]}
                raw = json.dumps(paths, sort_keys=True, separators=(",", ":")).encode("ascii")
                self.assertEqual(hashlib.sha256(raw).hexdigest(), anchor)
                later = ("layered_steady", "elliptic_t6_0", "layered_controls")
                if schema != "ASC-NATIVE-TRIAL-5":
                    later += ("unequal_space_1", "tcopula_zero_0", "unequal_controls")
                for operation in later:
                    with self.assertRaisesRegex(ValueError, "envelope or operation"):
                        input_paths(operation, schema)

    @unittest.skipUnless(sys.platform == "linux", "Linux native envelope source maps")
    def test_eager_import_audit_detects_missing_transitive_dependency(self):
        from tools.check_p05_registration import check_imports
        from tools.run_native_science import ENVELOPE, input_paths
        role = "unequal_space_1"
        paths = input_paths(role, ENVELOPE)
        check_imports({role: paths})
        with self.assertRaisesRegex(ValueError, "asc/spatial_mesh.py"):
            check_imports({role: set(paths) - {"asc/spatial_mesh.py"}})

    def test_r40_retains_distinct_stage_anchors(self):
        construction = state.load("workspace_construction.json")
        development = state.load("development.json")
        stage = state.load("scientific_roadmap.json")["stages"][4]
        for field in ("registration", "transient_registration", "steady_gate", "source_binding", "verification"):
            changed = copy.deepcopy(construction)
            changed["reusable_components"][field]["sha256"] = "0" * 64
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "immutable evidence"):
                state.validate_component_checkpoint(ROOT, development, changed, stage)

    def test_r39_rejects_changed_runtime_or_scientific_provenance(self):
        construction = state.load("workspace_construction.json")
        development = state.load("development.json")
        stage = state.load("scientific_roadmap.json")["stages"][4]
        for name in ("registration", "evidence", "source_binding", "verification"):
            changed = copy.deepcopy(construction)
            changed["unequal_diffusivity_student_t"][name]["sha256"] = "0" * 64
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "immutable evidence"):
                state.validate_unequal_checkpoint(ROOT, development, changed, stage)

    def test_r42_acceptance_keeps_r41_and_binds_original_event(self):
        construction = state.load("workspace_construction.json")
        stage = state.load("scientific_roadmap.json")["stages"][4]
        state.validate_s2_route(construction, stage)
        event = construction["sequential_provenance"]
        self.assertEqual(event["previous"], "state/workspace_construction.json#conditioning_replay")
        original = (ROOT / event["acceptance"]["path"]).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(original).hexdigest(), event["acceptance"]["sha256"])
        acceptance = json.loads(original)
        self.assertEqual(acceptance["revision"], "5441383aac02d10cfbc35c1468a144dc4efdaeed")
        self.assertEqual(acceptance["previous_checkpoint"], construction["conditioning_replay"]["checkpoint"])
        self.assertFalse(acceptance["producer"]["general_admission"])
        self.assertFalse(acceptance["production_enabled"])
        self.assertEqual(len(acceptance["holds"]), 9)
        changed = copy.deepcopy(stage)
        changed["previous_evidence"] = "state/workspace_construction.json#reusable_components"
        with self.assertRaisesRegex(ValueError, "current checkpoint"):
            state.validate_s2_route(construction, changed)

    def test_frozen_history_is_independent_of_current_route(self):
        construction = state.load("workspace_construction.json")
        development = state.load("development.json")
        stage = state.load("scientific_roadmap.json")["stages"][4]
        changed = copy.deepcopy(stage)
        changed["latest_evidence"] = "unmeasured"
        for validate in (state.validate_interface_checkpoint, state.validate_nonseparable_checkpoint,
                         state.validate_unequal_checkpoint):
            validate(ROOT, development, construction, changed)
        with self.assertRaisesRegex(ValueError, "current checkpoint"):
            state.validate_s2_route(construction, changed)
        changed = copy.deepcopy(stage)
        changed["evidence_history"].pop(1)
        with self.assertRaisesRegex(ValueError, "immutable evidence"):
            state.validate_s2_route(construction, changed)


if __name__ == "__main__":
    unittest.main()
