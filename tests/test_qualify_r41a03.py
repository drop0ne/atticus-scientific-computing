import json
import unittest
from unittest.mock import patch

from tools import qualify_r41a03 as qualification


class TestRegisteredVerifierQualification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reg = json.loads((qualification.ROOT / qualification.REGISTRATION).read_bytes())
        cls.rows = {r["id"]: r for r in reg["mutations"]}
        cls.captures = qualification.Captures(reg)
        cls.spec = qualification.active._spec()

    def test_mathematical_refusal_for_each_registered_fault(self):
        for name, row in self.rows.items():
            with self.subTest(mutation=name):
                result = qualification.mutation(row, self.captures, self.spec)
                self.assertEqual(result["status"], "PASS", result)
                self.assertEqual(result["control_status"], "PASS")
                self.assertEqual(result["observed_diagnostic"], row["expected_diagnostic"])
                self.assertTrue(result["witness"])
                if name.startswith("factor_"):
                    independent = result["producer_sample_mutation"]
                    self.assertEqual(independent["status"], "PASS", independent)
                    self.assertEqual(independent["observed_diagnostic"], row["expected_diagnostic"])
                    self.assertNotEqual(independent["original_chunk_digest"], independent["mutant_chunk_digest"])

    def test_unexpected_success_and_unrelated_refusal_fail(self):
        row = self.rows["factor_orientation"]
        for mode in ("accept", "unrelated"):
            def simulate(_row, result, _captures, _spec):
                result["control_status"] = "PASS"

                def check():
                    if mode == "unrelated":
                        raise ValueError("Elliptical identity")
                return check
            with self.subTest(mode=mode), patch.object(qualification, "factor", simulate):
                result = qualification.mutation(row, self.captures, self.spec)
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["observed_diagnostic"], "MUTANT_ACCEPTED" if mode == "accept" else "Elliptical identity")

    def test_refusal_during_control_is_a_failure(self):
        row = self.rows["wrong_conditional_df"]
        with patch.object(qualification.active, "verify", side_effect=ValueError(row["expected_diagnostic"])):
            result = qualification.mutation(row, self.captures, self.spec)
        self.assertEqual(result["status"], "FAIL")
        self.assertNotEqual(result["control_status"], "PASS")
        self.assertIn("traceback", result)
