"""Exercise both public entry points and the registered R41-A adversarial comparison."""
from fractions import Fraction
import unittest

from asc.elliptical import condition, condition_law, make_law

from tools.conditioning_r41a_reference import load_cases
from tools.run_conditioning_r41a import run_gate


class ConditioningR41A(unittest.TestCase):
    def test_registered_matrix_and_historical_mutation(self):
        result = run_gate(load_cases())
        self.assertEqual((result["case_total"], result["api_calls"]), (45, 90))
        self.assertEqual((result["expected_accept"], result["expected_refuse"]), (29, 16))
        for case in result["cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(case["status"], "PASS", case["problems"])
        for api in ("indexed", "named"):
            with self.subTest(mutation=api):
                self.assertEqual(result["mutation"]["result"][api]["status"], "REJECTED")
        self.assertEqual(result["status"], "PASS")

    def test_indefinite_rounded_student_covariance(self):
        # Follow-up representability case discovered after the original 45-case run.
        a, b, c = (float.fromhex(s) for s in (
            "0x1.fffffffffffecp-1", "0x1.fffffffffffedp-1", "0x1.fffffffffffefp-1"))
        scatter = [[a, b, 0.0], [b, c, 0.0], [0.0, 0.0, 1.0]]
        self.assertGreater(Fraction(a) * Fraction(c) - Fraction(b)**2, 0)
        # df 2 -> 3 and unit innovation give unit scatter gain and covariance factor 3.
        self.assertLess(Fraction(3*a) * Fraction(3*c) - Fraction(3*b)**2, 0)
        axes, loc = ["X", "Y", "Z"], [0.0, 0.0, 0.0]
        parent = make_law(axes, loc, scatter, 2)
        with self.assertRaisesRegex(ValueError, "covariance"):
            condition(loc, scatter, 2, 2, 1.0)
        with self.assertRaisesRegex(ValueError, "covariance"):
            condition_law(parent, "Z", 1.0)
        # A supplied strict-PD parent must also have a representable v1 covariance.
        with self.assertRaisesRegex(ValueError, "covariance"):
            make_law(axes, loc, scatter, 3)
        with self.assertRaisesRegex(ValueError, "covariance"):
            condition(loc, scatter, 3, 2, 0.0)
