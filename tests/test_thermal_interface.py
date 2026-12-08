"""Portable adversarial replay of original synthetic material-interface evidence."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from tools.verify_thermal_interface import check_cancel_sample, verify, verify_study

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/interface_statistics_001"


class InterfaceReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        names = [f"interface_{study}_{n}" for study in ("space","time") for n in (1,2,3)]
        cls.results = {name:json.loads((EVIDENCE/(name+".json")).read_bytes())["result"]
                       for name in [*names,"interface_homogeneous"]}

    def test_refinement_and_homogeneous_limit(self):
        report = verify_study(self.results)
        self.assertEqual(len(report["cases"]),7)
        self.assertEqual(len(report["orders"]["space"]),2)
        self.assertEqual(len(report["orders"]["time"]),2)
        missing = self.results.copy()
        missing.pop("interface_homogeneous")
        with self.assertRaisesRegex(ValueError,"complete"):
            verify_study(missing)

    def test_materials_axis_identity_and_face_law(self):
        original = self.results["interface_space_1"]
        for defect in ("swap","zero","arithmetic_mean","axis","location"):
            bad = copy.deepcopy(original)
            materials = bad["fixture"]["materials"]
            if defect=="swap":
                materials["left"],materials["right"] = materials["right"],materials["left"]
            elif defect=="zero":
                materials["right"]["volumetric_capacity_J_m3_K"] = 0.0
            elif defect=="arithmetic_mean":
                bad["contact_conductance_W_per_K"] *= (125.0/80.0)
            elif defect=="axis":
                bad["temperature"]["axes"] = ["time","x","y"]
                bad["temperature_sha256"] = binding(bad["temperature"])
            else:
                bad["x_centers"]["values"][0] = 0.0
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                verify(bad)

    def test_swapped_physical_materials_with_authentic_metadata_and_end_powers(self):
        bad = copy.deepcopy(self.results["interface_space_1"])
        # Reversing both equal-length layers preserves total resistance, the end
        # temperatures and both end powers. Reflect the steady profile about
        # its mean end temperature to obtain precisely the swapped-material field.
        field = bad["steady_temperature"]
        ny, nx = field["shape"]
        original = field["values"]
        field["values"] = [293.15 + 308.15 - original[j*nx + (nx-1-i)] for j in range(ny) for i in range(nx)]
        with self.assertRaisesRegex(ValueError, "steady cell temperatures"):
            verify(bad)

    def test_contact_discontinuity_and_balanced_field_changes(self):
        for key in ("temperature","contact_temperature","steady_temperature","interval_mean_temperature"):
            bad = copy.deepcopy(self.results["interface_space_1"])
            values = bad[key]["values"]
            values[-3] += 0.03125
            values[-2] -= 0.03125
            if key=="temperature":
                bad["temperature_sha256"] = binding(bad["temperature"])
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(bad)

    def test_compensating_source_or_face_errors(self):
        for key in ("boundary_power_out","cumulative_heat_out","material_energy","cumulative_source_heat",
                    "contact_power_left_to_right","contact_heat_left_to_right","interval_source_heat"):
            bad = copy.deepcopy(self.results["interface_space_1"])
            if key in ("boundary_power_out","cumulative_heat_out","material_energy","cumulative_source_heat"):
                bad[key]["left"]["values"][-1] += 0.25
                bad[key]["right"]["values"][-1] -= 0.25
            else:
                vals = bad[key]["values"]
                vals[-1] += 0.25
                vals[-2] -= 0.25
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify(bad)

    def test_cancel_sample_must_bind_the_advanced_cell(self):
        for sample in ([True,300.], [1,293.15], [1,float("nan")], [2,300.]):
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                check_cancel_sample(sample)
