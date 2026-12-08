"""Portable falsification checks against the original Debian physical field capture."""

import copy
import hashlib
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import array, quantity_array, unpack, unpack_quantity
from tools.verify_heat_rod import verify

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/heat_rod_001"


class HeatRodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads((EVIDENCE / "heat.json").read_bytes())["result"]

    def test_all_original_bytes_and_study_axes(self):
        manifest = json.loads((EVIDENCE / "manifest.json").read_bytes())
        for name, item in manifest["captures"].items():
            data = (EVIDENCE / name).read_bytes()
            self.assertEqual((len(data), hashlib.sha256(data).hexdigest()), (item["bytes"], item["sha256"]))
        checked = verify(self.result)
        self.assertEqual(checked["field_values"], 790)
        self.assertEqual(len(checked["orders"]["time"]), 2)
        self.assertEqual(len(checked["orders"]["space"]), 2)
        self.assertEqual(checked["empirical_validation"], "NOT_RUN")

    def test_dimensioned_arrays_do_not_change_dimensionless_contract(self):
        dimensionless = array([2], ["space"], [1, 2])
        distance = quantity_array([2], ["space"], [1, 2], "m")
        self.assertEqual(unpack_quantity(distance, ["space"], "m"), ([2], [1.0, 2.0]))
        for wrong in ("s", None, ["m"]):
            with self.subTest(unit=wrong), self.assertRaises(ValueError):
                unpack_quantity(distance, ["space"], wrong)
        with self.assertRaises(ValueError):
            unpack_quantity(dimensionless, ["space"], "m")
        with self.assertRaises(ValueError):
            unpack(distance, ["space"])

    def test_wrong_problem_or_semantics_rejected(self):
        mutations = [
            (("fixture", "material", "conductivity_W_m_K"), 99.0),
            (("fixture", "reference_temperature_K"), 0.0),
            (("cases", 0, "temperature_difference", "units"), "J"),
            (("cases", 0, "temperature_difference", "axes"), ["space", "time"]),
            (("cases", 1, "times", "values", 2), 499.0),
            (("cases", 2, "coordinates", "values", 1), 0.03),
            (("cases", 0, "completed_steps"), True),
            (("cases", 4), self.result["cases"][3]),
            (("interrupted", "accepted_field"), []),
            (("empirical_validation",), "PASS"),
            (("status",), "FAIL"),
        ]
        for path, replacement in mutations:
            bad = copy.deepcopy(self.result)
            target = bad
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = replacement
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify(bad)

    def test_altered_boundary_interior_or_initial_field_rejected(self):
        for index, value, error in ((0, 0.01, "boundaries"), (1, 0.2, "initial sine"),
                                    (13, 7.6, "temperature"), (13, float("nan"), "ARRAY_VALUE")):
            case = copy.deepcopy(self.result)
            case["cases"][0]["temperature_difference"]["values"][index] = value
            with self.subTest(index=index, value=value), self.assertRaisesRegex(ValueError, error):
                verify(case)

    def test_opposing_flux_errors_cannot_hide_in_total_heat(self):
        case = copy.deepcopy(self.result)
        row = case["cases"][0]
        row["cumulative_left_out"]["values"][1] += 1
        row["cumulative_right_out"]["values"][1] -= 1
        with self.assertRaisesRegex(ValueError, "end heat"):
            verify(case)
