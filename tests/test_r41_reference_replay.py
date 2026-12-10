"""Regression checks for strict reference equality and independent input bindings."""
import copy
import math
import unittest

from tools.replay_r41a03 import require_same_study, result_inventory


class ReferenceReplayTests(unittest.TestCase):
    def setUp(self):
        self.study = {"comparisons": 1, "checks": {"example": [{"pass": True, "observed": 0.0}]},
                      "downstream": {"ordinal": 1}}

    def test_exactness_refuses_signed_zero_type_change_and_adjacent_float(self):
        for replacement in (-0.0, 0, math.nextafter(0.0, math.inf)):
            with self.subTest(repr=repr(replacement)):
                changed = copy.deepcopy(self.study)
                changed["checks"]["example"][0]["observed"] = replacement
                with self.assertRaisesRegex(ValueError, "bit-exact study"):
                    require_same_study(changed, self.study)
        self.assertEqual(require_same_study(self.study, self.study)["statistical_records"], 1)

    def test_consumed_inventory_includes_stream_state_and_order(self):
        result = {"fixture": {"samples": [1.0, 2.0], "checkpoint": [4, 5]}}
        original = result_inventory(result)
        result["fixture"]["checkpoint"].reverse()
        self.assertNotEqual(original, result_inventory(result))
        result["fixture"]["checkpoint"].reverse()
        result["fixture"]["samples"].reverse()
        self.assertNotEqual(original, result_inventory(result))
