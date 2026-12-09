"""Verifier-only analytic test double. These values never serve as producer evidence."""
import copy
import unittest

from asc.numerical_arrays import binding, quantity_array
from tools import verify_layered_thermal as verifier


class LayeredSteadyVerification(unittest.TestCase):
    def setUp(self):
        fixture = verifier.checked_json(verifier.TRIALS/"layered_thermal_v1.json", 2077, verifier.STEADY_SHA)
        reference = verifier.checked_json(verifier.TRIALS/"layered_steady_reference_v1.json", 1525, verifier.REFERENCE_SHA)
        def array(values, unit, axis):
            return quantity_array([len(values)], [axis], values, unit)
        power = reference["x_power_W"]["binary64"]
        self.result = {"schema": fixture["result_schema"], "operation": "layered_steady", "status": "PASS",
            "scope": fixture["scope"], "empirical_validation": fixture["empirical_validation"],
            "fixture_sha256": verifier.STEADY_SHA, "descriptor_sha256": binding(fixture["descriptor"]),
            "thermal_resistance_K_W": 0.95, "cell_region": [0, 0, 1, 1, 2, 2],
            "faces": array(fixture["descriptor"]["geometry"]["faces_m"], "m", "x"),
            "centers": array([v["binary64"] for v in reference["centers_m"]], "m", "x"),
            "temperature": array([v["binary64"] for v in reference["temperature_K"]], "K", "x"),
            "face_power": array([power]*7, "W", "x"),
            "interface_temperature": array([v["binary64"] for v in reference["interface_temperature_K"]], "K", "component"),
            "boundary_power_out": array([-power,power], "W", "component"),
            "cell_source": array([0.0]*6, "W", "x"), "material_source": array([0.0]*3, "W", "component")}
        self.result["temperature_sha256"] = binding(self.result["temperature"])

    def test_closed_form_reference(self):
        self.assertEqual(verifier.verify(self.result)["status"], "PASS")

    def test_independent_sign_source_layout_and_scope_controls(self):
        changes = (("face_power", "values", [-p for p in self.result["face_power"]["values"]]),
                   ("boundary_power_out","values", list(reversed(self.result["boundary_power_out"]["values"]))),
                   ("interface_temperature","values", list(reversed(self.result["interface_temperature"]["values"]))),
                   ("cell_source","values",[1.,-1.,0.,0.,0.,0.]),
                   ("faces","values",[0.,.12,.2,.35,.5,.75,1.]), ("centers","units","s"),
                   ("temperature", "shape", [3,2]), ("material_source","values",[.1,-.1,0.]))
        for key, field, value in changes:
            with self.subTest(key=key,field=field), self.assertRaises(ValueError):
                result=copy.deepcopy(self.result)
                result[key][field]=value
                result["temperature_sha256"]=binding(result["temperature"])
                verifier.verify(result)
        for key,value in (("cell_region",[False,0,1,1,2,2]),("thermal_resistance_K_W", True),
                          ("scope","PRODUCTION"),("descriptor_sha256","0"*64),("extra",0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verifier.verify({**self.result,key:value})

    def test_rehashed_coordinated_wrong_temperature_rejected(self):
        result=copy.deepcopy(self.result)
        result["temperature"]["values"]=[v+0.2 for v in result["temperature"]["values"]]
        result["temperature_sha256"]=binding(result["temperature"])
        with self.assertRaisesRegex(ValueError, "closed-form cell temperatures"):
            verifier.verify(result)


class LayeredTransientVerification(unittest.TestCase):
    def test_first_step_oracle_requires_one_step_and_all_faces(self):
        fixture, cases = verifier._transient_inputs()
        op = "layered_space_1"
        first = cases[op]["first_step"]
        payload = {"schema": "ASC-LAYERED-STEP-1", "operation": op,
                   "fixture_sha256": verifier.TRANSIENT_SHA,
                   "descriptor_sha256": binding(fixture["operations"][op]),
                   "completed_steps": 1, "time_s": 0.390625,
                   "temperature": quantity_array([6], ["x"], first["full_K"], "K"),
                   "face_power": quantity_array([7], ["x"], first["all_face_power_W"], "W")}
        verifier.check_cancel_sample(payload)
        initial = cases[op]["observations"][0]["full_K"]
        for key,changed in (("temperature",quantity_array([6],["x"],initial,"K")),
                            ("face_power",quantity_array([7],["x"],first["all_face_power_W"][::-1],"W")),
                            ("completed_steps",True),("time_s",0.0)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verifier.check_cancel_sample({**payload, key:changed})

    def test_exact_family_membership_precedes_individual_verification(self):
        with self.assertRaisesRegex(ValueError, "complete thermal family"):
            verifier.verify_study({"layered_steady": {}})
