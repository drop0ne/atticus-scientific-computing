"""Independently replay the archived bounded statistical fields and falsify their claims."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import array, binding, unpack
from asc.statistical_arrays import statistical_array, unpack_statistical
from tools.verify_statistical_foundations import verify

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/interface_statistics_001/statistics.json"


class StatisticalFoundationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads(EVIDENCE.read_bytes())["result"]

    def setUp(self):
        self.result = copy.deepcopy(self.original)
        self.samples = self.result["sampling"]

    def test_archived_fields_replay(self):
        checked = verify(self.result)
        self.assertEqual(checked["status"], "VERIFIED")
        self.assertEqual(checked["sampling"]["pairs"], 512)
        self.assertEqual(checked["sampling"]["chunks"], 8)
        self.assertEqual(checked["markov_cases"], 5)
        self.assertEqual(checked["ou_cases"], 5)
        exact = checked["exact_covariances"]
        self.assertEqual(exact["population"]["denominator"], "5")
        self.assertEqual(exact["frequency_sample"]["denominator"], "6")
        self.assertEqual(exact["reliability_sample"]["denominator"], "34/7")
        self.assertIsNone(exact["sample"]["signed_squared_correlation"][0][3])

    def test_versioned_axes_preserve_old_contract(self):
        wrapped = statistical_array([1, 2], ["draw", "variable"], [1, 2])
        self.assertEqual(unpack_statistical(wrapped, ["draw", "variable"]), ([1, 2], [1., 2.]))
        with self.assertRaises(ValueError):
            unpack(wrapped, ["draw", "variable"])
        with self.assertRaises(ValueError):
            array([1], ["draw"], [1])
        with self.assertRaises(ValueError):
            statistical_array([65], ["draw"], [1]*65)
        with self.assertRaises(ValueError):
            statistical_array([2], ["time"], [1, 2])

    def test_swapped_draws_preserve_all_sample_moments_but_fail(self):
        chunk = self.samples["chunks"][0]
        values = chunk["samples"]["values"]
        values[:4] = values[2:4] + values[:2]
        chunk["sha256"] = binding(chunk["samples"])
        with self.assertRaisesRegex(ValueError, "sample identity"):
            verify(self.result)

    def test_partial_buffer_state_and_stream_path(self):
        self.samples["checkpoint"]["buffer_pos"] = 4
        with self.assertRaisesRegex(ValueError, "Philox checkpoint"):
            verify(self.result)
        self.samples["checkpoint"] = self.original["sampling"]["checkpoint"]
        self.samples["stream"]["spawn_path"] = [12]
        with self.assertRaisesRegex(ValueError, "stream provenance"):
            verify(self.result)

    def test_suffix_hash_is_bound_to_actual_data(self):
        self.samples["restart_suffix_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "restored suffix"):
            verify(self.result)

    def test_null_and_denominators(self):
        row = self.result["covariance"][-1]
        row["correlation"][0][3] = 0.
        with self.assertRaisesRegex(ValueError, "undefined correlation"):
            verify(self.result)
        row["correlation"][0][3] = None
        row["denominator"] = self.result["covariance"][3]["denominator"]
        with self.assertRaisesRegex(ValueError, "denominator"):
            verify(self.result)

    def test_covariance_missing_rows_and_psd_repair(self):
        self.result["covariance"][0]["used_row_ids"][-1] = 4
        with self.assertRaisesRegex(ValueError, "complete-case identity"):
            verify(self.result)
        self.result["covariance"][0] = self.original["covariance"][0]
        self.result["matrix_checks"]["indefinite"]["repair"] = "CLIP_NEGATIVE_EIGENVALUE"
        with self.assertRaisesRegex(ValueError, "original PSD"):
            verify(self.result)

    def test_marginals_independently_checked(self):
        for field in ("cdf", "quantiles", "empirical_cdf", "empirical_quantiles"):
            with self.subTest(field=field):
                result = copy.deepcopy(self.original)
                result["sampling"][field]["Y"][2] += 0.05
                with self.assertRaises(ValueError):
                    verify(result)

    def test_sparse_transition_and_degenerate_ou(self):
        values = self.result["markov"][1]["values"]
        values[0] += 1e-14
        values[2] -= 1e-14
        with self.assertRaisesRegex(ValueError, "Markov exact powers"):
            verify(self.result)
        self.result["markov"] = self.original["markov"]
        self.result["ou"][-1]["variance"] = 1e-15
        with self.assertRaisesRegex(ValueError, "deterministic variance"):
            verify(self.result)

    def test_small_time_variance_cancellation(self):
        self.result["ou"][1]["variance"] = 0.
        with self.assertRaisesRegex(ValueError, "conditional variance"):
            verify(self.result)

    def test_invalid_normalization_cannot_be_accepted(self):
        self.result["negative_controls"]["unnormalized_transition"] = "PASS"
        with self.assertRaisesRegex(ValueError, "rejection controls"):
            verify(self.result)
