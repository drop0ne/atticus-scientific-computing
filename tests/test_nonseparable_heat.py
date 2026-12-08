"""Independent replay and balanced falsifications of the original tangential contact study."""
import copy
import json
from pathlib import Path
import unittest

from asc.numerical_arrays import binding
from tools.verify_nonseparable_heat import verify, verify_study

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/nonseparable_copula_001"


class NonseparableHeatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {
            op: json.loads((ARCHIVE/(op+".json")).read_bytes())["result"]
            for study in ("space", "time") for index in range(1, 4)
            for op in [f"nonsep_{study}_{index}"]
        }

    def setUp(self):
        self.result = copy.deepcopy(self.results["nonsep_space_2"])

    def test_registered_orders_and_two_direction_contact(self):
        checked = verify_study(self.results)
        self.assertEqual(checked["status"], "PASS")
        self.assertEqual(set(checked["orders"]), {"space", "time"})
        for row in checked["cases"].values():
            low, high = row["final_contact_power_range_W"]
            self.assertLess(low, 0)
            self.assertGreater(high, 0)
            self.assertLess(row["result_bytes"], 62000)

    def test_strip_permutation_preserves_the_total(self):
        for name, failure in (("contact_power_left_to_right", "ordered discrete contact power"),
                              ("contact_heat_left_to_right", "ordered discrete strip heat")):
            with self.subTest(name=name):
                result = copy.deepcopy(self.result)
                values = result[name]["values"]
                values[-1], values[-2] = values[-2], values[-1]
                with self.assertRaisesRegex(ValueError, failure):
                    verify(result)

    def test_reversed_layer_assignment(self):
        result = self.result
        materials = result["fixture"]["descriptor"]["materials"]
        materials.reverse()
        result["descriptor_sha256"] = binding(result["fixture"]["descriptor"])
        with self.assertRaisesRegex(ValueError, "registered nonseparable fixture"):
            verify(result)

    def test_local_trace_jump_and_compensating_field_change(self):
        result = self.result
        field = result["temperature"]
        nx = field["shape"][-1]
        index = len(field["values"])-nx+nx//2-1
        field["values"][index] += 0.05
        field["values"][index-1] -= 0.05
        result["temperature_sha256"] = binding(field)
        # Two left-material cells of equal heat capacity have opposite disturbances.
        with self.assertRaisesRegex(ValueError, "contact from returned cell temperatures|one-sided"):
            verify(result)

    def test_wrong_conductance(self):
        result = self.result
        d = result["fixture"]["descriptor"]
        nx, ny = d["meshes"][1]
        g = d["geometry"]
        area = g["thickness_m"]*g["length_y_m"]/ny
        k = [m["conductivity_W_m_K"] for m in d["materials"]]
        result["contact_conductance_W_per_K"] = (sum(k)/2)*area/(g["length_x_m"]/nx)
        with self.assertRaisesRegex(ValueError, "contact conductance"):
            verify(result)

    def test_one_sided_extrapolation_uses_more_than_the_face_pair(self):
        field = self.result["temperature"]
        nx = field["shape"][-1]
        # Perturb second neighbor only; the separate face interpolation is identical.
        field["values"][-nx+nx//2-2] -= 0.02
        field["values"][-nx+nx//2-3] += 0.02
        self.result["temperature_sha256"] = binding(field)
        with self.assertRaisesRegex(ValueError, "one-sided contact"):
            verify(self.result)

    def test_opposite_cell_heats_preserve_layer_and_total(self):
        deposited = self.result["interval_source_heat"]["values"]
        deposited[0] -= 1.0
        deposited[1] += 1.0
        with self.assertRaisesRegex(ValueError, "integrated cell source"):
            verify(self.result)

    def test_axis_and_layer_identity(self):
        result = self.result
        result["temperature"]["axes"] = ["time","x","y"]
        result["temperature_sha256"] = binding(result["temperature"])
        with self.assertRaises(ValueError):
            verify(result)
        result = copy.deepcopy(self.results["nonsep_space_2"])
        material = result["material_energy"]
        material["left"], material["right"] = material["right"], material["left"]
        with self.assertRaisesRegex(ValueError, "layer inventory"):
            verify(result)
