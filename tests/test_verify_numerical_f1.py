"""Replay F1 fixture claims without NumPy, and reject changed bindings, metrics and outcomes."""
import builtins
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import verify_numerical_f1 as replay


class F1ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Use current Git blobs for the synthetic binding so depth-one CI checks
        # every negative case, including on Windows with checkout conversion.
        root = replay.ROOT
        cls.revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        cls.sample = json.loads((root / "evidence/numerical_f1_001/local.json").read_bytes())
        cls.sample["source"] = {"revision": cls.revision, "recorded_inputs_clean": True,
                                "sha256": replay.source_manifest(root, cls.revision).copy()}

    def verify(self, report):
        return replay.verify_report(report, expected_revision=self.revision)

    def test_clean_report_replays_mathematics_without_loading_native_solver(self):
        original_import = builtins.__import__
        def limited_import(name, *args, **kwargs):
            if name.partition(".")[0] == "numpy":
                self.fail("offline replay attempted to import NumPy")
            return original_import(name, *args, **kwargs)
        with patch("builtins.__import__", side_effect=limited_import), patch.object(replay.f1, "solve", side_effect=AssertionError):
            outcome = self.verify(self.sample)
        self.assertEqual(outcome["status"], "VERIFIED", outcome)
        self.assertEqual((outcome["successful_vectors"], outcome["expected_rejections"]), (6, 15))
        self.assertEqual(outcome["analytic_correctness"], "PASS")
        self.assertEqual(outcome["execution_authenticity"], "UNKNOWN")
        self.assertEqual(outcome["native_resource_enforcement"], "UNKNOWN")
        self.assertEqual(outcome["rejected_vector_replay"], "UNAVAILABLE")

    def test_wrong_vector_and_forged_forward_or_backward_reports_fail(self):
        for field, bad in ((("result", "values"), [0.0, 0.0]), (("result", "shape"), [2.0]),
                           (("result", "values"), [0, 0]), (("reference", "forward_limit_exact"), "1000"),
                           (("reference", "asc_exact_solve_verified"), 1), (("residual", "norm_inf_exact"), "0"),
                           (("residual", "backward_error_exact"), "0"), (("condition_inf", "value"), 3.0)):
            with self.subTest(field=field):
                report = deepcopy(self.sample)
                row = report["trial"]["cases"][0]
                row[field[0]][field[1]] = bad
                self.assertEqual(self.verify(report)["status"], "INVALID")
        report = deepcopy(self.sample)
        row = report["trial"]["cases"][0]
        row["result"]["values"] = [0.0, 0.0]
        # Even internally recomputed fields cannot promote a failing vector.
        _, req, _, analytic = next(replay.f1.fixtures())
        row["reference"] = replay.f1.check_reference(req, row["result"], analytic)
        row["residual"] = replay.residual_record(req, row["result"]["values"])[0]
        self.assertEqual(self.verify(report)["status"], "INVALID")

    def test_exact_revision_scope_artifact_and_closed_case_set(self):
        self.assertEqual(replay.verify_report(self.sample, expected_revision="0"*40)["status"], "INVALID")
        for path, value in ((("source", "sha256", "tools/validate_state.py"), "a"*64),
                            (("source", "recorded_inputs_clean"), False), (("artifact", "sha256"), "a"*64),
                            (("artifact", "bytes"), 15718051.0), (("artifact", "license_files", "LICENSE.txt"), "b"*64),
                            (("publisher_bundle_sha256",), "c"*64), (("trial", "openblas_threads_observed"), True),
                            (("trial", "production_admission"), "PASS"), (("trial", "trial_cpu_ns"), 11_000_000_000)):
            with self.subTest(path=path):
                report = deepcopy(self.sample)
                parent = report
                for k in path[:-1]:
                    parent = parent[k]
                parent[path[-1]] = value
                self.assertEqual(self.verify(report)["status"], "INVALID")
        for duplicate in (False, True):
            report = deepcopy(self.sample)
            rows = report["trial"]["cases"]
            if duplicate:
                rows[-1] = rows[0]
            else:
                rows.pop()
            self.assertEqual(self.verify(report)["status"], "INVALID")

    def test_rejection_code_phase_absent_vector_and_exact_tolerance(self):
        for name, field, value in (("singular", "status", "OK"), ("singular", "execution", "PASS"),
                                   ("singular", "solve_and_condition_wall_ns", self.sample["trial"]["trial_wall_ns"]),
                                   ("conditioning", "result", {"dtype": "float64", "shape": [2], "values": [1.0, 1.0]}),
                                   ("negative_tolerance", "residual_check", "PASS"),
                                   ("nan", "solve_and_condition_wall_ns", 1)):
            report = deepcopy(self.sample)
            next(c for c in report["trial"]["cases"] if c["case"] == name)[field] = value
            self.assertEqual(self.verify(report)["status"], "INVALID")
        report = deepcopy(self.sample)
        row = next(c for c in report["trial"]["cases"] if c["case"] == "zero_tolerances")
        row["residual"]["limit_exact"] = "1"
        self.assertEqual(self.verify(report)["status"], "INVALID")

    def test_cli_rejects_duplicate_keys_nonfinite_values_and_incomplete_setup(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "f1.json"
            for data in (b'{"trial":0,"trial":1}', b'{"x":NaN}', b'{"trial":{"status":"FAIL","stage":"SETUP"}}'):
                path.write_bytes(data)
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(replay.main([str(path), "--revision", self.revision]), 1)
