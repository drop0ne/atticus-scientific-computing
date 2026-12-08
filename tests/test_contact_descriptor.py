"""Portable checks for the second version of the thermal descriptor."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from asc.thermal_descriptor import validate

ROOT = Path(__file__).resolve().parents[1]


class ContactDescriptorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.descriptor = json.loads((ROOT / "trials/nonseparable_heat_v1.json").read_bytes())["descriptor"]

    def test_registered_descriptor(self):
        self.assertEqual(validate(self.descriptor), binding(self.descriptor))

    def test_invalid_mode_material_location_or_refinement(self):
        changes = [
            (("schema",), "ASC-THERMAL-PROBLEM-1"),
            (("model","modes",0,"x_harmonic"), True),
            (("model","modes",1,"contact_scaling"), "CONTINUOUS"),
            (("model","modes",2,"decay_rate_per_s"), 0.),
            (("geometry","interface_x_m"), 0.25),
            (("materials",1,"volumetric_capacity_J_m3_K"), 1e6),
            (("boundaries","x"), "MANUFACTURED_NEUMANN"),
            (("limits","space_strip_continuum_fraction"), [0.5]),
            (("limits","time_max_semidiscrete_K"), [-1.,0.3,0.1]),
        ]
        for path, replacement in changes:
            data = copy.deepcopy(self.descriptor)
            obj = data
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = replacement
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(data)
