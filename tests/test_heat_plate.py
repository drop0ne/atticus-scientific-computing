"""Independent falsification of retained rectangular plate partitions."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from asc.spatial_mesh import RectangularMesh
from tools.verify_heat_plate import verify, verify_study

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence/spatial_heat_001"


class PlateGeometryTests(unittest.TestCase):
    def test_unrepresentable_physical_stencil_rejected_before_assembly(self):
        from trials.heat_plate import rectangular_operator

        for length in (1.0e200, 1.0e-200):
            with self.subTest(length=length), self.assertRaisesRegex(ValueError, "stencil weights"):
                rectangular_operator(RectangularMesh(length, .5, 4, 6))

    def test_malformed_geometry_or_field_extent_rejected(self):
        for inputs in ((0.0, .5, 4, 6), (1.0, float("nan"), 4, 6), (1.0, .5, True, 6),
                       (1.0, .5, 4, 64), (1.0, 5e-324, 4, 6)):
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                RectangularMesh(*inputs)
        with self.assertRaisesRegex(ValueError, "ARRAY_LAYOUT"):
            RectangularMesh(1.0, .5, 63, 63).nodal_history(2, [300.0]*8192, "K")


class HeatPlateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {f"plate_{study}_{level}": json.loads((EVIDENCE / f"plate_{study}_{level}.json").read_bytes())["result"]
                     for study in ("space", "time") for level in (1, 2, 3)}

    def test_retained_fields_and_independent_refinement(self):
        review = verify_study(self.cases)
        self.assertEqual(len(review["cases"]), 6)
        self.assertEqual(len(review["orders"]["time"]), 2)
        self.assertEqual(len(review["orders"]["space"]), 2)
        for row in review["cases"].values():
            self.assertLess(row["result_bytes"], 65536)
        self.assertEqual(review["cases"]["plate_space_3"]["field_values"], 1275)

    def test_geometry_axis_and_operator_evidence(self):
        case = self.cases["plate_space_1"]
        mutations = [(("mesh", "x", "values", 1), 0.251), (("mesh", "intervals_xy"), [6, 4]),
                     (("temperature", "axes"), ["time", "x", "y"]),
                     (("temperature", "shape"), [3, 5, 7]),
                     (("mesh", "boundaries", "left"), case["mesh"]["boundaries"]["right"]),
                     (("operator", "nnz"), case["operator"]["nnz"] - 1),
                     (("operator", "entries_sha256"), "0"*64),
                     (("face_probe_W", "right"), case["face_probe_W"]["left"])]
        for path, value in mutations:
            bad = copy.deepcopy(case)
            obj = bad
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify(bad, "plate_space_1")

    def test_corrupt_evolved_field_even_with_fresh_hash(self):
        bad = copy.deepcopy(self.cases["plate_space_1"])
        # Paired interior changes preserve the stored sum.
        data = bad["temperature"]["values"]
        data[35 + 6] += 0.5
        data[35 + 7] -= 0.5
        bad["temperature_sha256"] = binding(bad["temperature"])
        with self.assertRaisesRegex(ValueError, "fully discrete field"):
            verify(bad)

    def test_regrouped_or_moved_heat(self):
        for key in ("cumulative_heat_out", "boundary_power_out"):
            bad = copy.deepcopy(self.cases["plate_space_1"])
            bad[key]["left"]["values"][-1] += 1.0
            bad[key]["right"]["values"][-1] -= 1.0
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "individual"):
                verify(bad)
        bad = copy.deepcopy(self.cases["plate_space_1"])
        bad["stored_excess_energy"]["values"][1] += 1
        with self.assertRaisesRegex(ValueError, "stored internal energy"):
            verify(bad)

    def test_partition_binding_and_completeness(self):
        removed = self.cases.copy()
        removed.pop("plate_time_1")
        with self.assertRaisesRegex(ValueError, "six-part"):
            verify_study(removed)
        with self.assertRaisesRegex(ValueError, "identity"):
            verify(self.cases["plate_space_1"], "plate_time_1")
