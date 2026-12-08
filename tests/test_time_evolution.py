"""Portable decay contract checks against measured SciPy outputs and altered trajectories."""

from copy import deepcopy
import unittest

from asc.dev_time_evolution import check_request, check_sample, check_trajectory, request_for
from asc.numerical_arrays import array, binding
from trials.time_evolution import solve_decay


# Five native RK45 dense-output observations from the coarse scalar and fine vector trials.
SCALAR = [1.0, 0.7786511408241588, 0.6061545869186027, 0.4722761985394589, 0.36809007647621694]
VECTOR = [1.0, 0.125, 0.7788007830712694, 0.04598493014757692,
          0.6065306597125275, 0.016916910409124544, 0.47236655274104195,
          0.00622338355076236, 0.3678794411715459, 0.002289454863951149]


class TimeEvolutionTests(unittest.TestCase):
    def setUp(self):
        self.req = request_for("vector", 2)
        self.t = self.req["observation_time"]
        self.state = array([5, 2], ["time", "component"], VECTOR)

    def test_measured_trajectory_and_increasing_accuracy_requirement(self):
        coarse = array([5, 1], ["time", "component"], SCALAR)
        metrics = check_trajectory("scalar", 0, self.t, coarse)
        self.assertEqual(metrics["absolute_errors_time_major"][0], "0")
        self.assertAlmostEqual(float(metrics["max_absolute_error"]), 0.0003760727940307345, places=14)
        with self.assertRaisesRegex(ValueError, "analytic global error"):
            check_trajectory("scalar", 2, self.t, coarse)
        metrics = check_trajectory("vector", 2, self.t, self.state)
        self.assertEqual(len(metrics["relative_errors_time_major"]), 10)
        self.assertLess(float(metrics["max_relative_error"]), 1.3e-9)

    def test_altered_late_component_still_positive_and_monotone_fails(self):
        # Corrupt only the small second component at the final time.
        self.state["values"][-1] *= 1.01
        with self.assertRaisesRegex(ValueError, "analytic global error"):
            check_trajectory("vector", 2, self.t, self.state)

    def test_rejects_wrong_axes_grid_initial_state_and_nonfinite(self):
        mutations = [
            ("axes", lambda t, s: s.update(axes=["component", "time"])),
            ("duplicate_time", lambda t, s: t["values"].__setitem__(2, 0.25)),
            ("missing_component", lambda t, s: s["values"].pop()),
            ("initial", lambda t, s: s["values"].__setitem__(1, 0.1249)),
            ("zero", lambda t, s: s["values"].__setitem__(-1, 0.0)),
            ("nonmonotone", lambda t, s: s["values"].__setitem__(3, 0.125)),
            ("nonfinite", lambda t, s: s["values"].__setitem__(3, float("nan"))),
        ]
        for label, mutate in mutations:
            with self.subTest(label):
                t, state = deepcopy(self.t), deepcopy(self.state)
                mutate(t, state)
                with self.assertRaises(ValueError):
                    check_trajectory("vector", 2, t, state)

    def test_rejects_unapproved_request_and_limits_before_native_import(self):
        for change in ({"method": "Radau"}, {"rtol": 0.1}, {"extra": 1}, {"model": "unknown"}):
            with self.subTest(change), self.assertRaisesRegex(ValueError, "UNSUPPORTED_DECAY_REQUEST"):
                solve_decay({**self.req, **change})
        check_request(self.req)
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_RHS_BUDGET"):
            solve_decay(self.req, 9000)

    def test_rejects_altered_binding_mesh_counts_or_fabricated_error(self):
        scalar = request_for("scalar", 0)
        state = array([5, 1], ["time", "component"], SCALAR)
        sample = {"request": scalar, "request_sha256": binding(scalar), "time": self.t, "state": state,
                  "errors": check_trajectory("scalar", 0, self.t, state), "solver_wall_ns": 1,
                  "verification_wall_ns": 1, "trace": {"status": "REACHED_END", "accepted_mesh": [0.0, 0.1, 1.0],
                  "accepted_steps": 2, "nfev": 14, "observed_rhs_calls": 14, "njev": 0, "nlu": 0,
                  "rejected_steps": "UNKNOWN"}}
        check_sample("scalar", 0, sample)
        for changes in ({"accepted_steps": True}, {"observed_rhs_calls": 13}, {"rejected_steps": 0},
                        {"accepted_mesh": [0.0, 0.1, 0.9]}):
            with self.subTest(changes), self.assertRaises(ValueError):
                check_sample("scalar", 0, {**sample, "trace": {**sample["trace"], **changes}})
        for update in ({"request_sha256": "a"*64}, {"errors": {**sample["errors"], "max_relative_error": "0"}}):
            with self.subTest(update), self.assertRaises(ValueError):
                check_sample("scalar", 0, {**sample, **update})
