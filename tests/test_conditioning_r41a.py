"""Exercise both public entry points and the registered R41-A adversarial comparison."""
import unittest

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
