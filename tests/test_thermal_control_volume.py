"""Descriptor, shared thermal assembly and compatibility checks independent of candidate execution."""
import copy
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

    def test_asymmetric_half_cell_resistances(self):
        self.assertAlmostEqual(face_conductance(0.5,0.02,8.,0.4,50.), 0.5/(0.02/8. + 0.4/50.))
        with self.assertRaises(ValueError):
            face_conductance(0.5,0.02,0.,0.4,50.)
