"""Fixed thermal descriptor, independently constructed controls and measured-field falsifications."""
import copy
import json
import os
from pathlib import Path
import unittest

from asc.numerical_arrays import binding, quantity_array
from asc.thermal_descriptor import validate
from tools.verify_unequal_diffusivity import check_cancel_sample, verify, verify_study
from trials.unequal_diffusivity import validate_case

ROOT = Path(__file__).resolve().parents[1]
TRIALS = ROOT / "trials"
CAPTURES = Path(os.environ.get("ASC_R39_CAPTURE_DIRECTORY", ROOT / "evidence/unequal_diffusivity_student_t_001"))


class ThermalContractTests(unittest.TestCase):
    def test_descriptor_binds_geometry_material_order_coefficients_schedule_and_limits(self):
        spec = json.loads((TRIALS / "unequal_diffusivity_v1.json").read_bytes())
        template = spec["descriptor"]
        self.assertEqual(validate(template), binding(template))
        for op in spec["operations"]:
            validate_case(op)
        with self.assertRaises(ValueError):
            validate_case("unequal_space_4")
        for key, mutate in (
            ("schema", lambda d: d.update(schema="ASC-THERMAL-PROBLEM-2")),
            ("order", lambda d: d["materials"].reverse()),
            ("capacity", lambda d: d["materials"][1].update(volumetric_capacity_J_m3_K=2e6)),
            ("steps", lambda d: d["time"]["step_counts"].reverse()),
            ("threshold", lambda d: d["limits"].update(fully_discrete_K=1.0)),
            ("typed observation", lambda d: d["time"]["observations_s"].__setitem__(0, 0)),
        ):
            with self.subTest(mutation=key):
                bad = copy.deepcopy(template)
                mutate(bad)
                with self.assertRaises(ValueError):
                    validate(bad)

    def test_mock_acknowledgement_rejects_initial_field_wrong_strip_and_type(self):
        # Synthetic parser probes exercise refusals only. Live cancellation requires the supervisor.
        contract = json.loads((TRIALS / "unequal_cancel_reference_v1.json").read_bytes())
        refs = contract["reference_binary64"]
        sample = {
            **contract["fixed_observation_fields"],
            "temperature": quantity_array([4, 4], ["y", "x"], refs["temperature_K"], "K"),
            "contact_power_left_to_right": quantity_array([4], ["y"], refs["strip_power_W"], "W"),
        }
        for change in (
            lambda r: r["temperature"].update(values=refs["initial_temperature_K"]),
            lambda r: r["contact_power_left_to_right"]["values"].reverse(),
            lambda r: r.update(time_s=0.0),
            lambda r: r.update(completed_steps=True),
            lambda r: r["temperature"].update(axes=["x", "y"]),
            lambda r: r.update(fixture_sha256="0" * 64),
        ):
            bad = copy.deepcopy(sample)
            change(bad)
            with self.assertRaises(ValueError):
                check_cancel_sample(bad)


class ThermalCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CAPTURES.is_dir() and "ASC_R39_CAPTURE_DIRECTORY" not in os.environ:
            raise unittest.SkipTest("measured unequal-diffusivity capture set unavailable")
        fixture = json.loads((TRIALS / "unequal_diffusivity_v1.json").read_bytes())
        cls.results = {op: json.loads((CAPTURES / (op + ".json")).read_bytes())["result"]
                       for op in fixture["operations"]}

    def test_orders_equal_control_traces_and_signed_locations(self):
        report = verify_study(self.results)
        rows = report["cases"]
        self.assertEqual(rows["unequal_equal_control"]["r38_comparisons"], 575)
        self.assertEqual(rows["unequal_space_1"]["traces"]["quadratic"], "NOT_APPLICABLE")
        self.assertTrue(rows["unequal_space_3"]["negative_terminal_strips"])
        self.assertEqual(2, len(report["orders"]["space"]))
        self.assertEqual(2, len(report["orders"]["time"]))

    def test_compensating_cell_changes_and_permutations(self):
        op = "unequal_space_2"
        for name in ("temperature", "interval_mean_temperature", "interval_source_heat",
                     "contact_power_left_to_right", "contact_heat_left_to_right", "contact_temperature"):
            with self.subTest(name=name):
                bad = copy.deepcopy(self.results[op])
                values = bad[name]["values"]
                values[-1], values[-2] = values[-2], values[-1]
                if name == "temperature":
                    bad["temperature_sha256"] = binding(bad[name])
                with self.assertRaises(ValueError):
                    verify(bad, op)

    def test_cell_balance_rejects_opposite_deposits_inside_the_oracle_heat_tolerance(self):
        op = "unequal_space_2"
        bad = copy.deepcopy(self.results[op])
        deposits = bad["interval_source_heat"]["values"]
        # Each perturbation is within the registered 20-microjoule source
        # comparison. They cancel in the layer but exceed the 2-microjoule cell limit.
        deposits[0] += 1e-5
        deposits[1] -= 1e-5
        with self.assertRaisesRegex(ValueError, "cell_balance_J"):
            verify(bad, op)

    def test_unordered_axes_and_swapped_layer_inventories(self):
        op = "unequal_time_1"
        for name in ("temperature", "material_energy", "cumulative_source_heat"):
            with self.subTest(name=name):
                bad = copy.deepcopy(self.results[op])
                if name == "temperature":
                    bad[name]["axes"] = ["time", "x", "y"]
                    bad["temperature_sha256"] = binding(bad[name])
                else:
                    d = bad[name]
                    d["left"], d["right"] = d["right"], d["left"]
                with self.assertRaises(ValueError):
                    verify(bad, op)
