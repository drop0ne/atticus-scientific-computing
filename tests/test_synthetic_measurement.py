"""Falsification of the two fixed downstream statistical slices on the archived evidence."""
import copy
import json
import unittest
from pathlib import Path

from tools.synthetic_measurement_trial import FIXTURE, score, verify_adapter, verify_measurement

ROOT = Path(__file__).resolve().parents[1]


class SyntheticMeasurementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads(FIXTURE.read_bytes())
        cls.receipt = json.loads((ROOT/"evidence/interface_statistics_001/synthetic_measurement.json").read_bytes())

    def test_range_and_missing_semantics(self):
        for value in (False, 6, "UNKNOWN"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                score([value,3,5,5],self.spec["scales"])
        record = copy.deepcopy(self.receipt["measurement"])
        record["holdout"][1]["missing"][0][1] = "UNAVAILABLE"
        with self.assertRaisesRegex(ValueError, "reason-coded"):
            verify_measurement(record,self.spec)

    def test_fit_and_heldout_projection_are_bound(self):
        for key in ("covariance","loading","heldout_projection"):
            record = copy.deepcopy(self.receipt["measurement"])
            if key == "covariance":
                record[key][0][1] = 0
            else:
                record[key][0] += .25
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_measurement(record,self.spec)

    def test_event_order_direction_and_restart(self):
        for fault in ("direction","order","checkpoint","stream"):
            result = copy.deepcopy(self.receipt["adapter"])
            draws = list(self.receipt["uniforms"])
            if fault == "direction":
                result["events"][0]["active_tenths"] += 1
            elif fault == "order":
                result["events"][0],result["events"][1] = result["events"][1],result["events"][0]
            elif fault == "checkpoint":
                result["checkpoint"]["next_draw"] -= 1
            else:
                draws[0] = 1-draws[0]
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                verify_adapter(result,draws,self.spec)
