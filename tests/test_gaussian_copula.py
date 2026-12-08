"""Falsify the copula dependence and stream while preserving selected marginal summaries."""

import copy
import json
import math
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from tools.verify_gaussian_copula import CASES, verify, verify_study

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT/"evidence/nonseparable_copula_001"


class GaussianCopulaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = {op: json.loads((EVIDENCE/(op+".json")).read_bytes())["result"] for op in CASES}

    def setUp(self):
        self.result = copy.deepcopy(self.original["copula_positive"])

    def seal(self):
        source, xy = [], []
        for chunk in self.result["chunks"]:
            chunk["sha256"] = binding({k:v for k,v in chunk.items() if k != "sha256"})
            for name, pairs in (("source_uniforms",source),("marginals",xy)):
                items = chunk[name]["values"]
                pairs.extend([items[i:i+2] for i in range(0,len(items),2)])
        split = self.result["stream"]["restart_after_pairs"]
        self.result["restart_suffix_sha256"] = binding([source[split:],xy[split:]])
        return xy

    def test_all_three_correlations_and_registered_bounds(self):
        checked = verify_study(self.original)
        refs = [row["quadrant_reference"] for row in checked["cases"].values()]
        self.assertLess(refs[0], refs[1])
        self.assertEqual(refs[1], 0.25)
        self.assertLess(refs[1], refs[2])
        self.assertEqual(checked["comparisons"], 12)
        self.assertEqual(sum(row["sample_pairs"] for row in checked["cases"].values()), 1536)
        damaged = {op:self.original[op] for op in CASES[:-1]}
        with self.assertRaisesRegex(ValueError, "incomplete copula family"):
            verify_study(damaged)

    def test_shuffled_marginal_preserves_empirical_cdf_exactly(self):
        # Reverse the first output chunk's Y values, preserving both marginal multisets.
        first = self.result["chunks"][0]["marginals"]["values"]
        before = sorted(first[1::2])
        first[1::2] = reversed(first[1::2])
        self.assertEqual(before, sorted(first[1::2]))
        self.seal()
        with self.assertRaisesRegex(ValueError,"draw-by-draw Gaussian"):
            verify(self.result)

    def test_wrong_correlation_sign_with_original_labels_and_source_stream(self):
        for chunk in self.result["chunks"]:
            raw = chunk["source_uniforms"]["values"]
            xy = chunk["marginals"]["values"]
            for i in range(0,len(raw),2):
                radius = math.sqrt(-2*math.log1p(-raw[i]))
                angle = 2*math.pi*raw[i+1]
                a, noise = radius*math.cos(angle), radius*math.sin(angle)
                wrong_b = -0.75*a + math.sqrt(1-0.75**2)*noise
                xy[i+1] = -math.log(math.erfc(wrong_b/math.sqrt(2))/2)
        self.seal()
        with self.assertRaisesRegex(ValueError,"draw-by-draw Gaussian"):
            verify(self.result, "copula_positive")

    def test_reordered_full_pairs_preserve_joint_empirical_distribution(self):
        first = self.result["chunks"][0]
        for name in ("marginals","source_uniforms"):
            values = first[name]["values"]
            values[:4] = values[2:4] + values[:2]
        self.seal()
        with self.assertRaisesRegex(ValueError,"raw copula draw"):
            verify(self.result)

    def test_wrong_spawn_path_and_restart(self):
        for name in ("spawn_path","checkpoint","final","restart_suffix_sha256"):
            damaged = copy.deepcopy(self.result)
            damaged[name] = self.original["copula_negative"][name]
            with self.subTest(name=name), self.assertRaises(ValueError):
                verify(damaged)

    def test_joint_counts_must_match_actual_pairs(self):
        for key in ("quadrant_count","concordant_count"):
            bad = copy.deepcopy(self.result)
            bad["observed"][key] += 1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"joint counts"):
                verify(bad)

    def test_marginal_axis_and_payload_completeness(self):
        for defect in ("axes","missing","rho","scope"):
            bad = copy.deepcopy(self.result)
            if defect == "axes":
                bad["chunks"][0]["marginals"]["axes"] = ["variable","draw"]
                chunk = bad["chunks"][0]
                chunk["sha256"] = binding({k:v for k,v in chunk.items() if k != "sha256"})
            elif defect == "missing":
                bad["chunks"].pop()
            elif defect == "rho":
                bad["rho"] = -0.75
            else:
                bad["empirical_validation"] = "PASS"
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                verify(bad)
