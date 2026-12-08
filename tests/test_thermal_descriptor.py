"""Portable descriptor validation and independent steady-field replay."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from asc.thermal_descriptor import from_interface_fixture,validate
from tools.verify_thermal_poisson import verify

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT/"evidence/interface_statistics_001"


class ThermalDescriptorTests(unittest.TestCase):
    def test_two_registered_instances_and_layout_guards(self):
        steady = json.loads((ROOT/"trials/thermal_poisson_v1.json").read_bytes())
        transient = from_interface_fixture(json.loads((ROOT/"trials/thermal_interface_v1.json").read_bytes()))
        for d in (steady,transient):
            self.assertEqual(validate(d),binding(d))
        changes = (("geometry","interface_x_m",0.8),("outputs","max_result_bytes",65537),
                   ("coordinates","location","NODES"),("model","name","OTHER"),
                   ("time","step_counts",[1]),("boundaries","y","PERIODIC"),("limits","order",[2.1,1.8]),
                   ("limits","max_continuum_K",[2.0]),("model","excess_K",10**400))
        for key,inner,value in changes:
            bad = copy.deepcopy(steady)
            bad[key][inner] = value
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate(bad)
        for key in ("conductivity_W_m_K","volumetric_capacity_J_m3_K"):
            bad=copy.deepcopy(transient)
            bad["materials"][1][key] = 0.0
            with self.assertRaises(ValueError):
                validate(bad)
        bad = copy.deepcopy(transient)
        bad["time"]["observations_s"][1] = 3.0
        with self.assertRaisesRegex(ValueError,"timestep"):
            validate(bad)

    def test_nonseparable_excess_requires_two_independent_spatial_factors(self):
        descriptor = json.loads((ROOT/"trials/nonseparable_heat_v1.json").read_bytes())["descriptor"]
        self.assertEqual(validate(descriptor), binding(descriptor))
        for index in (0, 2):
            with self.subTest(index=index):
                bad = copy.deepcopy(descriptor)
                bad["model"]["modes"][index]["left_amplitude_K"] = 0
                with self.assertRaisesRegex(ValueError, "nonseparable"):
                    validate(bad)

    def test_nonseparable_h_and_dt_refinements_vary_one_parameter_each(self):
        descriptor = json.loads((ROOT/"trials/nonseparable_heat_v1.json").read_bytes())["descriptor"]
        # A non-square bounded grid and different time budgets still satisfy the same study design.
        descriptor["meshes"] = [[4,3], [8,6], [16,12], [16,12], [16,12], [16,12]]
        descriptor["time"]["step_counts"] = [64,64,64,4,8,16]
        self.assertEqual(validate(descriptor), binding(descriptor))
        cases = (
            ([[4,4]]*6, [256]*6),
            ([[4,3], [8,3], [16,12], [16,12], [16,12], [16,12]], [64,64,64,4,8,16]),
            (descriptor["meshes"], [64,128,256,4,8,16]),
            (descriptor["meshes"][:3] + [[8,6]]*3, [64,64,64,4,8,16]),
            (descriptor["meshes"], [64,64,64,4,4,16]),
        )
        for meshes, counts in cases:
            with self.subTest(meshes=meshes, counts=counts):
                bad = copy.deepcopy(descriptor)
                bad["meshes"], bad["time"]["step_counts"] = meshes, counts
                with self.assertRaisesRegex(ValueError, "refinement"):
                    validate(bad)

    def test_scalar_thresholds_reject_array_substitution(self):
        steady = json.loads((ROOT/"trials/thermal_poisson_v1.json").read_bytes())
        transient = from_interface_fixture(json.loads((ROOT/"trials/thermal_interface_v1.json").read_bytes()))
        for descriptor, key in ((steady, "max_discrete_K"), (transient, "trace_K")):
            descriptor["limits"][key] = [descriptor["limits"][key]]
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate(descriptor)

    def test_contact_aligns_with_an_actual_interior_face(self):
        steady = json.loads((ROOT/"trials/thermal_poisson_v1.json").read_bytes())
        length = steady["geometry"]["length_x_m"]
        for distance in (1e-15, length-1e-15):
            steady["geometry"]["interface_x_m"] = distance
            with self.subTest(distance=distance), self.assertRaisesRegex(ValueError, "insufficient cells"):
                validate(steady)
        steady["geometry"]["interface_x_m"] = length/8
        self.assertEqual(validate(steady), binding(steady))
        transient = from_interface_fixture(json.loads((ROOT/"trials/thermal_interface_v1.json").read_bytes()))
        for fraction in (0.25, 0.75):
            transient["geometry"]["interface_x_m"] = fraction * transient["geometry"]["length_x_m"]
            with self.subTest(fraction=fraction), self.assertRaisesRegex(ValueError, "insufficient cells"):
                validate(transient)

    def test_closed_form_source_and_signed_poisson_heat(self):
        r = json.loads((EVIDENCE/"thermal_poisson.json").read_bytes())["result"]
        self.assertEqual(verify(r)["status"],"PASS")
        for defect in ("field","heat","source","contact"):
            bad = copy.deepcopy(r)
            case = bad["cases"][0]
            if defect=="field":
                case["temperature"]["values"][0] += 0.125
                case["temperature"]["values"][1] -= 0.125
                case["temperature_sha256"] = binding(case["temperature"])
            elif defect=="heat":
                case["boundary_out_W"]["left"] += 0.5
                case["boundary_out_W"]["right"] -= 0.5
            elif defect=="source":
                case["cell_source"]["values"][0] += 0.125
                case["cell_source"]["values"][1] -= 0.125
            else:
                case["contact_left_to_right_W"] *= -1
            with self.subTest(defect=defect),self.assertRaises(ValueError):
                verify(bad)
