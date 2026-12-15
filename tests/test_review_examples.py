"""Check the fixed research examples and challenge their independent targets."""
from unittest import TestCase
from unittest.mock import patch

from tools import run_review_examples as demo


class ReviewExamples(TestCase):
    def test_three_examples(self):
        report = demo.review()
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["student"]["word_distance"], 1)
        self.assertEqual(report["systems"]["two_rhs_solution"], [[0, -6], [1, 3]])

    def test_covariance_substitution(self):
        row = demo.condition(demo._request())
        row["direct"]["words"]["covariance"] = row["direct"]["exact_covariance_one_round"]
        with self.assertRaisesRegex(ValueError, "stored law"):
            demo._review_student(row)

    def test_degrees_are_integers(self):
        row = demo.condition(demo._request())
        row["direct"]["exact"]["df"] = 5.0
        with self.assertRaisesRegex(ValueError, "exact conditional law"):
            demo._review_student(row)

    def test_witness_normalization_even_if_shared_checker_agrees(self):
        original = demo.compute_matrix

        def altered(*args, **kwargs):
            result = original(*args, **kwargs)
            if result.get("classification") == "INCONSISTENT":
                result["inconsistency_witness"] = demo._matrix([[-4], [2]])
            return result

        with patch.object(demo, "compute_matrix", altered), patch.object(demo, "verify_matrix", return_value=True):
            with self.assertRaisesRegex(ValueError, "rank-one classification or certificate"):
                demo.review()

    def test_identical_equations_different_residuals(self):
        row = demo._regression()
        self.assertEqual(row["sse"], [0, 6])
        self.assertEqual(row["energies"], [14, 20])
        self.assertEqual(row["aggregate_sse"], [0, 83554268, 83554268])

    def test_corrupt_regression_despite_cooperating_checker(self):
        fake = demo._matrix([[2, 2], [1, 0]])
        with patch.object(demo, "compute_matrix", return_value=fake), patch.object(
                demo, "verify_matrix", return_value=True):
            with self.assertRaisesRegex(ValueError, "regression coefficients"):
                demo._regression()
