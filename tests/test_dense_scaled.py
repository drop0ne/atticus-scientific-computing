"""Portable scientific contract tests for the scaled synthetic F1 trial, without NumPy."""
from copy import deepcopy
from fractions import Fraction as Q
import math
import unittest

from asc.numerical_arrays import array, binding, matvec_bounds, unpack, vector_inf_norm
from tools.verify_dense_scaled import verify_case
from trials.dense_scaled_cases import FIXTURES, certificate, ill_condition_example, outward_residual, problem

F = {f.name: f for f in FIXTURES}


class DenseScaledTests(unittest.TestCase):
    def test_layout_and_binding(self):
        v = array([2], ["component"], [-0., 1])
        self.assertEqual(unpack(v, ["component"]), ([2], [0., 1.]))
        self.assertEqual(binding(v), binding(dict(reversed(list(v.items())))))
        self.assertNotEqual(binding(v), binding(array([2], ["time"], [0., 1.])))
        self.assertEqual(vector_inf_norm(v, "component"), array([], [], [1.]))
        for change in ({"shape": [True]}, {"shape": [65]}, {"dtype": "float32"}, {"units": "K"},
                       {"values": [-0., 1.]}, {"values": [0, 1]}, {"values": [math.inf, math.nan]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                unpack(v | change, ["component"])
        with self.assertRaises(ValueError):
            array([1], ["component"], [2**60+1])
        with self.assertRaises(ValueError):
            array([17, 17, 17], ["equation", "unknown", "time"], [1]*17**3)
        with self.assertRaises(ValueError):
            array([1, 1], ["time", "time"], [0])

    def test_interval_matvec_subnormal_and_cancellation(self):
        a = array([2, 3], ["equation", "unknown"], [1., 1., 1., 0., 2**-1074, 0.])
        vals = [1e16, 0.5, -1e16]
        x = array([3], ["unknown"], vals)
        bounds = matvec_bounds(a, x)
        for i in range(2):
            ref = sum(Q(u)*Q(v) for u, v in zip(a["values"][3*i:3*i+3], vals))
            self.assertLessEqual(Q(bounds["lower"]["values"][i]), ref)
            self.assertGreaterEqual(Q(bounds["upper"]["values"][i]), ref)
        aw = array([1, 1], ["equation", "unknown"], [1e300])
        with self.assertRaisesRegex(ValueError, "INTERVAL_OVERFLOW"):
            matvec_bounds(aw, array([1], ["unknown"], [1e300]))
        with self.assertRaisesRegex(ValueError, "MATVEC_SHAPE"):
            matvec_bounds(aw, x)

    def test_rank_one_conditions_and_known_solutions(self):
        for n in (8,16,32,64):
            p = problem(F[f"spd_{n}"])
            self.assertEqual(p["condition"], Q(3)-Q(2,n))
            for j in range(2):
                x = [row[j] for row in p["actual_x"]]
                self.assertEqual([sum(a*b for a,b in zip(r,x)) for r in p["a64"]],
                                 [row[j] for row in p["b64"]])

    def test_row_transform_preserves_reference_and_changes_condition(self):
        normal, reverse, scale = (problem(F[name]) for name in
                                  ("general", "general_row_permutation", "general_row_scaling"))
        self.assertEqual(normal["actual_x"], reverse["actual_x"])
        self.assertEqual(normal["actual_x"], scale["actual_x"])
        self.assertEqual(normal["condition"], reverse["condition"])
        self.assertGreater(scale["condition"], normal["condition"] * 10000)
        self.assertEqual(len({p["request_sha256"] for p in (normal, reverse, scale)}), 3)

    def test_original_and_binary64_references(self):
        p = problem(F["rounded_diagonal"])
        self.assertNotEqual(p["actual_x"], p["source_x"])
        for i in range(8):
            self.assertEqual(p["a64"][i][i]*p["actual_x"][i][0], p["b64"][i][0])
            self.assertEqual(p["source_a"][i][i]*p["source_x"][i][0], p["source_b"][i][0])

    def test_ill_condition_can_conceal_unit_forward_error(self):
        example = ill_condition_example()
        c = example["checks"]
        self.assertEqual(Q(c["forward_error"]), 1)
        self.assertLess(Q(c["backward_error"]), Q(1,10**13))
        self.assertTrue(c["residual_pass"])
        self.assertFalse(c["forward_pass"])

    def test_zero_rhs_and_negative_certificate(self):
        f = F["zero_rhs"]
        p = problem(f)
        x = array([f.n, 1], ["unknown", "rhs"], [0.] * f.n)
        def replay_row(result):
            cond = float(p["condition"])
            return {"case": f.name, "fixture_setup_ns": 0, "solve_and_condition_ns": [0]*3, "status": "OK",
                    "result": result, "request_sha256": p["request_sha256"],
                    "repeat_bindings": [binding({"result": result, "status": "OK", "condition_inf": cond})]*3,
                    "condition_inf": cond, "condition_inf_reference": str(p["condition"]),
                    "certificate": certificate(p,result), "outward_residual_upper": outward_residual(p,result),
                    "rational_verification_ns": 0, "interval_verification_ns": 0}
        row = replay_row(x)
        self.assertEqual(row["certificate"][0]["backward_error"], "0")
        verify_case(f, row)
        bad = deepcopy(row)
        bad["outward_residual_upper"][0] = 0.125
        with self.assertRaisesRegex(ValueError, "ALTERED_CERTIFICATE"):
            verify_case(f, bad)
        x["values"][0] = 1.
        # A substituted output with *all* digests and claims recomputed must still fail.
        with self.assertRaisesRegex(ValueError, "ERROR_BOUND"):
            verify_case(f, replay_row(x))

    def test_input_and_output_representability(self):
        for name in ("input_underflow","input_overflow"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, F[name].expected):
                problem(F[name])
        self.assertEqual(problem(F["output_underflow"])["actual_x"][-1][0], Q(1,2**1076))
        self.assertEqual(problem(F["output_overflow"])["actual_x"][-1][0], 2**1024)
