"""Read-only summary checks for verified repetitions, phase totals and actual outcomes."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.test_research_reuse_replay import fixture_report, _digest
from tools import summarize_research_reuse as summary


class ReuseSummaryTests(unittest.TestCase):
    def test_medians_use_whole_workflows_and_worker_peaks_before_aggregation(self):
        report = fixture_report()
        first = report["samples"]
        report["samples"] = []
        report["repeats"] = 3
        for index, (builds, peaks) in enumerate((((1, 100), (5, 14)), ((50, 50), (9, 7)), ((100, 1), (7, 18))), 1):
            samples = deepcopy(first)
            for sample in samples:
                sample["repeat"] = index
                sample["timing_ns"]["workflow"] = 1000 + index
                for i, step in enumerate(sample["steps"]):
                    usage = step["receipt"]["usage"]
                    usage["worker_pid"] += index
                    if sample["workflow"] == "polynomial_roundtrip":
                        step["timing_ns"]["build"] = builds[i]
                        usage["peak_rss_bytes"] = peaks[i]
                    step["receipt_sha256"] = _digest(step["receipt"])
            report["samples"].extend(samples)
        with patch("asc.local.execute", side_effect=AssertionError("worker started")):
            data = summary.summarize(report)
        self.assertEqual(data["total_calls"], 42)
        self.assertEqual(data["distinct_operation_count"], 8)
        self.assertEqual(data["distinct_operation_revision_count"], 9)
        self.assertEqual(data["setup_ns"], report["setup_ns"])
        self.assertEqual(data["shared_contract_operations"], {
            "math.rational.add": ["scalar_chain", "scalar_zero_divisor"],
            "math.rational.divide": ["scalar_chain", "scalar_zero_divisor"],
            "math.polynomial.integrate": ["polynomial_degree_limit", "polynomial_roundtrip"],
            "math.matrix.solve_general": ["affine_system", "affine_system_v2", "inconsistent_system", "inconsistent_system_v2"],
        })
        poly = data["workflows"]["polynomial_roundtrip"]
        self.assertEqual((poly["calls_per_repeat"], poly["total_calls"], poly["distinct_operation_count"]), (2, 6, 2))
        self.assertEqual(poly["median_ns"]["request_build"], 101)
        self.assertEqual(poly["median_ns"]["execute"], 40)
        self.assertEqual(poly["median_ns"]["sdk_verify"], 14)
        self.assertEqual(poly["median_ns"]["workflow"], 1002)
        self.assertEqual(poly["median_ns"]["workflow_with_independent_verify"], 1006)
        self.assertEqual(poly["median_peak_worker_rss_bytes"], 14)
        comparisons = data["comparisons"]
        self.assertEqual(comparisons["affine_system"],
                         {"revision_1_and_2_common_fields_equal": True, "revision_2_witness": None})
        self.assertTrue(comparisons["inconsistent_system"]["revision_1_and_2_common_fields_equal"])
        self.assertEqual(comparisons["degree_32"]["primitive_result_code"], "OUTPUT_LIMIT_EXCEEDED")
        rows = data["workflows"]
        self.assertEqual(rows["inconsistent_system"]["outcome"]["output"]["classification"], "INCONSISTENT")
        self.assertEqual(rows["scalar_zero_divisor"]["outcome"],
                         {"status": "ERROR", "code": "INVALID_OPERATION", "output": None, "mathematical": "NOT_RUN"})
        self.assertEqual(rows["scalar_chain"]["outcome"]["output"]["numerator"], "7")
        self.assertEqual(rows["inconsistent_system_v2"]["operation_revisions"], [("math.matrix.solve_general", "2")])
        self.assertEqual(rows["inconsistent_system"]["operation_revisions"], [("math.matrix.solve_general", "1")])
        self.assertEqual(rows["definite_degree_32"]["outcome"]["output"]["denominator"], "33")

    def test_half_units_are_exact_above_float_precision(self):
        n = 2**60
        self.assertEqual(summary._median([n, n+1]), str(n) + ".5")
        self.assertEqual(summary._median([n-1, n+1]), n)

    def test_cli_binds_original_bytes_and_refuses_tampering_or_duplicate_keys(self):
        report = fixture_report()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "report.json"
            original = json.dumps(report, indent=2).encode()
            path.write_bytes(original)
            def run(*args):
                stream = io.StringIO()
                with redirect_stdout(stream):
                    code = summary.main([str(path), *args])
                return code, json.loads(stream.getvalue())
            code, valid = run("--revision", report["revision"])
            self.assertEqual(code, 0)
            self.assertEqual(valid["report_sha256"], hashlib.sha256(original).hexdigest())
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(run("--revision", "b" * 40)[0], 1)
            report["samples"][0]["steps"][0]["receipt_sha256"] = "0" * 64
            path.write_text(json.dumps(report))
            self.assertEqual(run()[1]["status"], "INVALID")
            path.write_text('{"status":"x","status":"y"}')
            code, invalid = run()
            self.assertEqual(code, 1)
            self.assertNotIn("workflows", invalid)


class ArchivedEvidenceTests(unittest.TestCase):
    def test_r31_machine_state_matches_retained_evidence_bytes(self):
        root = Path(__file__).resolve().parents[1]
        state = json.loads((root / "state/workspace_construction.json").read_bytes())["scientific_reuse_benchmark"]
        for field in ("local_evidence", "windows_peer_preflight"):
            with self.subTest(field=field):
                entry = state[field]
                data = (root / entry["path"]).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(len(data), entry["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
