"""Portable checks on the registered asymmetric run, including balanced corruptions."""

import copy
import json
from pathlib import Path
import unittest

from tools.verify_asymmetric_rod import check_cancel_sample, verify

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/spatial_heat_001/asymmetric.json"


class AsymmetricRodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads(EVIDENCE.read_bytes())["result"]

    def setUp(self):
        self.result = copy.deepcopy(self.original)
        self.case = self.result["cases"][0]

    def test_registered_fields_reversal_and_refinement(self):
        checked = verify(self.result)
        self.assertEqual(checked["field_values"], 790)
        self.assertEqual(set(checked["orders"]), {"space", "time"})
        row = checked["cases"][0]
        for key, expected in (("initial_continuum_left_right_W", [58.9823, 3.8496]),
                              ("final_continuum_left_right_W", [26.9514, -3.5335])):
            for actual, stated in zip(row[key], expected, strict=True):
                self.assertAlmostEqual(actual, stated, delta=0.0001)

    def test_swapped_end_fields_preserve_aggregate(self):
        values = self.case["temperature"]["values"]
        width = self.case["interior_nodes"] + 2
        for start in range(0, len(values), width):
            values[start:start+width] = reversed(values[start:start+width])
        with self.assertRaisesRegex(ValueError, "boundary identity"):
            verify(self.result)

    def test_swapped_face_labels_preserve_total_heat(self):
        for unit, message in (("W", "signed face power"), ("J", "face heat integral")):
            record = copy.deepcopy(self.original)
            case = record["cases"][0]
            left, right = "left_out_" + unit, "right_out_" + unit
            case[left], case[right] = case[right], case[left]
            with self.subTest(unit=unit), self.assertRaisesRegex(ValueError, message):
                verify(record)

    def test_wrong_flux_sign_with_compensating_power(self):
        left, right = self.case["left_out_W"]["values"], self.case["right_out_W"]["values"]
        left[-1] += 2 * right[-1]
        right[-1] *= -1
        with self.assertRaisesRegex(ValueError, "signed face power"):
            verify(self.result)

    def test_omitted_boundary_lift_with_correct_endpoints(self):
        values = self.case["temperature"]["values"]
        width = self.case["interior_nodes"] + 2
        for i in range(len(values)):
            node = i % width
            if 0 < node < width-1:
                values[i] -= 15 * node/(width-1)
        with self.assertRaisesRegex(ValueError, "lifting"):
            verify(self.result)

    def test_interior_changes_with_unchanged_energy(self):
        values = self.case["temperature"]["values"]
        values[-3] += 0.5
        values[-4] -= 0.5
        with self.assertRaisesRegex(ValueError, "fully discrete temperature"):
            verify(self.result)

    def test_constant_energy_offset_closes_all_intervals(self):
        values = self.case["stored_energy"]["values"]
        values[:] = [v+5 for v in values]
        with self.assertRaisesRegex(ValueError, "stored energy"):
            verify(self.result)

    def test_balanced_end_heat_corruption(self):
        self.case["left_out_J"]["values"][1] += 2.5
        self.case["right_out_J"]["values"][1] -= 2.5
        with self.assertRaisesRegex(ValueError, "face heat integral"):
            verify(self.result)

    def test_wrong_step_budget_and_false_probe_rejected(self):
        self.result["interrupted"]["accepted_field"] = []
        with self.assertRaisesRegex(ValueError, "step budget"):
            verify(self.result)
        for value in ([True, 300.0], [1, 293.15], [1, float("nan")]):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "first step"):
                check_cancel_sample(value)
