"""Descriptor, shared thermal assembly and compatibility checks independent of candidate execution."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from asc.thermal_control_volume import face_conductance
from asc.thermal_problem import InvalidThermalProblem, UnsupportedThermalProblem, validate_problem
from trials.layered_thermal import validate_case


class InternalThermalTests(unittest.TestCase):
    def setUp(self):
        fixture = Path(__file__).resolve().parents[1] / "trials/layered_thermal_v1.json"
        self.problem = json.loads(fixture.read_bytes())["descriptor"]

    def test_admitted_descriptor_and_unknown_selector(self):
        self.assertEqual(binding(self.problem), validate_problem(self.problem))
        validate_case("layered_steady")
        with self.assertRaises(ValueError):
            validate_case("layered_operator")

    def test_original_rectangular_descriptors_through_versioned_entry(self):
        root = Path(__file__).resolve().parents[1] / "trials"
        original = json.loads((root / "unequal_diffusivity_v1.json").read_bytes())
        for descriptor in (original["descriptor"], original["equal_control_descriptor"],
                           json.loads((root / "thermal_poisson_v1.json").read_bytes())):
            self.assertEqual(binding(descriptor), validate_problem(descriptor))
            changed = copy.deepcopy(descriptor)
            changed["outputs"]["max_result_bytes"] = True
            with self.assertRaises(InvalidThermalProblem):
                validate_problem(changed)

    def test_invalid_coordinates_materials_units_and_budgets(self):
        for mutation in (
            lambda d: d["regions"].reverse(),
            lambda d: d["regions"][1].update(left_m=0.21),
            lambda d: d["regions"][0].update(C_J_m3_K=0.0),
            lambda d: d["regions"][0].update(k_W_m_K=-1.0),
            lambda d: d["regions"][1].update(id="left"),
            lambda d: d["units"].update(area="mm2"),
            lambda d: d["geometry"]["faces_m"].__setitem__(1,0.2),
            lambda d: d["geometry"].update(area_m2=float("nan")),
            lambda d: d["schedule"].update(steps=False),
            lambda d: d["budgets"].update(max_cells=4),
            lambda d: d["geometry"].update(unreviewed=0),
        ):
            bad = copy.deepcopy(self.problem)
            mutation(bad)
            with self.assertRaises(InvalidThermalProblem):
                validate_problem(bad)

    def test_unsupported_boundary_and_physics(self):
        for mutation in (
            lambda d: d.update(dimensions=2,axes=["y","x"]),
            lambda d: d["boundaries"]["left"].update(kind="ROBIN"),
            lambda d: d["physics"].update(source="ARBITRARY_EXPRESSION"),
        ):
            bad = copy.deepcopy(self.problem)
            mutation(bad)
            with self.assertRaises(UnsupportedThermalProblem):
                validate_problem(bad)

    def test_transient_descriptors_and_time_budget(self):
        root = Path(__file__).resolve().parents[1] / "trials"
        cases = json.loads((root / "layered_transient_v1.json").read_bytes())["operations"]
        for selector, descriptor in cases.items():
            validate_case(selector)
            self.assertEqual(binding(descriptor), validate_problem(descriptor))
        for key, value in (("steps", 513), ("observations_s", [0.,1.1,200.]),
                           ("observations_s", [0.,True,200.])):
            bad = copy.deepcopy(cases["layered_space_1"])
            bad["schedule"][key] = value
            with self.assertRaises(InvalidThermalProblem):
                validate_problem(bad)

    def test_legacy_call_rejects_non_json_layout_equivalence(self):
        original = json.loads((Path(__file__).resolve().parents[1] / "trials/unequal_diffusivity_v1.json").read_bytes())
        d = original["descriptor"]
        d["materials"] = tuple(d["materials"])
        with self.assertRaises(InvalidThermalProblem):
            validate_problem(d)

    @unittest.skipUnless(importlib.util.find_spec("scipy") and importlib.util.find_spec("numpy"), "native libraries unavailable")
    def test_internal_integrator_rejects_nonthermal_operators(self):
        import numpy as np
        from scipy.sparse import csr_array
        from asc.thermal_control_volume import crank_nicolson
        # Synthetic two-cell direct API inputs only; no registered measured selector.
        ok = csr_array([[2.,-1.],[-1.,2.]])
        for mass, operator, dt in (([True,1.],ok,0.1), ([1.,1.],ok,True),
                ([1.,1.],csr_array([[1.,1.],[1.,1.]]),0.1),
                ([1.,1.],csr_array([[1.,-1.],[-3.,1.]]),0.1),
                ([1.,1.],csr_array([[1.,-3.],[-3.,1.]]),0.1),
                ([1.,1.],np.asarray([[1.,0.],[0.,1.]]),0.1)):
            with self.assertRaises(ValueError):
                crank_nicolson(mass, operator, dt)

    def test_asymmetric_half_cell_resistances(self):
        self.assertAlmostEqual(face_conductance(0.5,0.02,8.,0.4,50.), 0.5/(0.02/8. + 0.4/50.))
        for value in (0., True, "10", float("nan")):
            with self.assertRaises(ValueError):
                face_conductance(0.5,0.02,value,0.4,50.)
