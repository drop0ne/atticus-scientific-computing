"""Analytic fixtures and negative checks for bounded exact matrix revision 1."""
from copy import deepcopy
from fractions import Fraction
import unittest
from unittest.mock import patch

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.dev_matrix import compute_matrix, verify_matrix


def integer(n):
    return {"type": "integer", "value": str(n)}


def rational(x):
    f = Fraction(x)
    return {"type": "rational", "numerator": str(f.numerator), "denominator": str(f.denominator)}


def matrix(rows):
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[rational(x) for x in row] for row in rows]}


class MatrixTests(unittest.TestCase):
    def check(self, op, a, b, expected):
        result = compute_matrix(op, a, b)
        self.assertEqual(result, expected)
        with patch("asc.dev_matrix.compute_matrix", side_effect=AssertionError("oracle re-entered kernel")):
            self.assertTrue(verify_matrix(op, a, b, result))
        bad = deepcopy(expected)
        if bad["type"] == "matrix":
            cell = bad["values"][0][0]
            bad["values"][0][0] = rational(Fraction(int(cell["numerator"]), int(cell["denominator"])) + 1)
        elif bad["type"] == "integer":
            bad = integer(int(bad["value"]) + 1)
        else:
            bad = rational(Fraction(int(bad["numerator"]), int(bad["denominator"])) + 1)
        self.assertFalse(verify_matrix(op, a, b, bad))

    def test_rectangular_operations_and_integer_input(self):
        a = matrix([["1/2", -1, 2], [3, 0, -4]])
        a["values"][0][1] = integer(-1)
        b = matrix([["-1/2", 1, 4], [3, 6, -4]])
        self.check("add", a, b, matrix([[0, 0, 6], [6, 6, -8]]))
        self.check("subtract", a, b, matrix([[1, -2, -2], [0, -6, 0]]))
        self.check("transpose", a, None, matrix([["1/2", 3], [-1, 0], [2, -4]]))
        b = matrix([[1, 2], [-1, 3], [2, 0]])
        self.check("multiply", a, b, matrix([["11/2", -2], [-5, 6]]))

    def test_pivot_swap_uses_augmented_rows_and_multiple_rhs(self):
        a = matrix([[0, "1/2"], [3, 1]])
        original = deepcopy(a)
        self.check("determinant", a, None, rational("-3/2"))
        self.check("inverse", a, None, matrix([["-2/3", "1/3"], [2, 0]]))
        self.check("solve", a, matrix([[1, 2], [5, -2]]), matrix([[1, -2], [2, 4]]))
        self.assertEqual(a, original)

    def test_rank_by_minors_including_skipped_columns(self):
        for rows, expected in [
            ([[0, 0], [0, 0]], 0),
            ([[0, 0, 2, 4], [0, 1, 0, 0], [0, 2, 0, 0]], 2),
            ([[0, 4], [0, 0], [2, 3], [4, 7]], 2),
            ([[0,0,0,1], [0,0,2,0], [0,3,0,0], [4,0,0,0]], 4),
        ]:
            with self.subTest(rows=rows):
                self.check("rank", matrix(rows), None, integer(expected))

    def test_singular_systems_do_not_qualify_on_residual_alone(self):
        a = matrix([[1, 2], [2, 4]])
        self.check("determinant", a, None, rational(0))
        self.check("rank", a, None, integer(1))
        for b in (matrix([[1], [2]]), matrix([[1], [3]])):
            with self.assertRaises(ContractError):
                compute_matrix("solve", a, b)
            self.assertFalse(verify_matrix("solve", a, b, matrix([[1], [0]])))
        with self.assertRaises(ContractError):
            compute_matrix("inverse", a)
        self.assertFalse(verify_matrix("inverse", a, None, matrix([[1,0], [0,1]])))

    def test_one_by_one_and_four_by_four(self):
        self.check("inverse", matrix([["-2/3"]]), None, matrix([["-3/2"]]))
        self.check("rank", matrix([[0]]), None, integer(0))
        a = matrix([[0,0,0,1], [0,0,2,0], [0,3,0,0], [4,0,0,0]])
        self.check("determinant", a, None, rational(24))
        self.check("solve", a, matrix([[1], [2], [3], [4]]), matrix([[1],[1],[1],[1]]))

    def test_shape_domain_and_exact_encoding(self):
        a, wide = matrix([[1, 2], [3, 4]]), matrix([[1, 2]])
        for op, left, right in (
            ("add", a, None), ("add", wide, a), ("transpose", a, a),
            ("multiply", wide, wide), ("solve", wide, a), ("solve", a, wide),
            ("inverse", wide, None), ("determinant", wide, None), ("gcd", a, a),
            ([], a, a),
        ):
            with self.subTest(op=op), self.assertRaises(ContractError):
                compute_matrix(op, left, right)
            self.assertFalse(verify_matrix(op, left, right, matrix([[0]])))
        for bad in (
            dict(wide, rows=True), dict(wide, columns=0), dict(wide, rows=5),
            dict(wide, rows=2), dict(wide, extra=0), dict(wide, values=[]),
            dict(wide, values=[[1,2]]), dict(wide, values=[[integer(0)]]),
            dict(wide, values=[[integer(0), {"type":"rational","numerator":"2","denominator":"4"}]]),
        ):
            with self.subTest(malformed=bad), self.assertRaises(ContractError):
                compute_matrix("rank", bad)
            self.assertFalse(verify_matrix("rank", bad, None, integer(1)))
        self.assertFalse(verify_matrix("transpose", wide, None, wide))
        self.assertFalse(verify_matrix("determinant", a, None, integer(-2)))
        self.assertFalse(verify_matrix("rank", a, None, rational(2)))
        self.assertFalse(verify_matrix("transpose", matrix([[1]]), None, dict(matrix([[1]]), values=[[integer(1)]])))

    def test_reduced_output_bound_with_cancellation(self):
        m = 10**128 - 1
        a = matrix([[m, m]])
        self.check("multiply", a, matrix([[m], [-m]]), matrix([[0]]))
        for op, x, y in (
            ("add", matrix([[m]]), matrix([[1]])),
            ("multiply", matrix([[Fraction(1,m)]]), matrix([[Fraction(1,m)]])),
            ("determinant", matrix([[m, 0], [0, m]]), None),
            ("inverse", matrix([[1,m,0], [0,1,m], [0,0,1]]), None),
        ):
            with self.subTest(op=op), self.assertRaises(OutputLimitError):
                compute_matrix(op, x, y)


class GeneralSolutionTests(unittest.TestCase):
    def check_solution(self, a, b, kind, r, s, free, particular, basis):
        expected = {"type": "linear_solution", "classification": kind, "rank": r,
                    "augmented_rank": s, "free_columns": free, "particular": particular,
                    "nullspace_basis": basis}
        self.assertEqual(compute_matrix("solve_general", a, b), expected)
        with patch("asc.dev_matrix._eliminate", side_effect=AssertionError("verifier used producer")):
            self.assertTrue(verify_matrix("solve_general", a, b, expected))
        return expected

    def test_overdetermined_unique_rational_and_row_swap(self):
        a = matrix([[0, 1], [2, 1], [2, 2]])
        b = matrix([["3/2"], ["5/2"], [4]])
        expected = self.check_solution(a, b, "UNIQUE", 2, 2, [], matrix([["1/2"], ["3/2"]]), [])
        self.assertFalse(verify_matrix("solve_general", a, b, dict(expected, classification="AFFINE")))
        self.assertFalse(verify_matrix("solve_general", a, b, dict(expected, particular=None)))
        with self.assertRaises(ContractError):
            compute_matrix("solve", a, b)

    def test_affine_basis_and_normalization_with_two_free_coordinates(self):
        a, b = matrix([[0, 1, 2, 0], [0, 0, 0, 2]]), matrix([[3], [2]])
        p = matrix([[0], [3], [0], [1]])
        v = matrix([[1], [0], [0], [0]])
        w = matrix([[0], [-2], [1], [0]])
        expected = self.check_solution(a, b, "AFFINE", 2, 2, [0, 2], p, [v, w])
        for updates in (
            {"particular": matrix([[1], [3], [0], [1]])},  # same coset, wrong origin
            {"particular": matrix([[0], [4], [0], [1]])},  # nonzero residual
            {"nullspace_basis": [matrix([[1], [-2], [1], [0]]), w]},  # same span
            {"nullspace_basis": [v, matrix([[0], [-2], [1], [1]])]},  # outside kernel
            {"free_columns": [2, 0], "nullspace_basis": [w, v]},
            {"free_columns": [0, 0]}, {"free_columns": [0, 1]}, {"free_columns": [True, 2]},
            {"rank": True}, {"rank": 2.0}, {"augmented_rank": 3},
            {"nullspace_basis": [v]}, {"particular": matrix([[0, 3, 0, 1]])},
            {"classification": "INCONSISTENT"}, {"unknown_field": 1},
        ):
            with self.subTest(updates=updates):
                self.assertFalse(verify_matrix("solve_general", a, b, dict(expected, **updates)))
        for invalid_cell in (integer(0), {"type": "rational", "numerator": "0", "denominator": "2"}):
            candidate = deepcopy(expected)
            candidate["nullspace_basis"][1]["values"][0][0] = invalid_cell
            self.assertFalse(verify_matrix("solve_general", a, b, candidate))

    def test_zero_system_and_augmented_rank_contradictions(self):
        a = matrix([[0] * 4 for _ in range(4)])
        zero = matrix([[0] for _ in range(4)])
        identity_columns = [matrix([[int(i == j)] for i in range(4)]) for j in range(4)]
        self.check_solution(a, zero, "AFFINE", 0, 0, [0, 1, 2, 3], zero, identity_columns)
        for coefficients, rhs, rank in (
            (a, matrix([[0], [0], [0], [1]]), 0),
            (matrix([[1, 2], [2, 4]]), matrix([[1], [3]]), 1),
            (matrix([[1, 0, 0, 1], [0, 1, 0, 2], [0, 0, 1, 3], [1, 1, 1, 6]]),
             matrix([[1], [1], [1], [4]]), 3),
        ):
            with self.subTest(rank=rank):
                expected = self.check_solution(coefficients, rhs, "INCONSISTENT", rank, rank + 1, [], None, [])
                wrong_vector = matrix([[0] for _ in range(coefficients["columns"])])
                for update in ({"classification": "AFFINE"}, {"augmented_rank": rank},
                               {"particular": wrong_vector}, {"free_columns": [0], "nullspace_basis": [wrong_vector]}):
                    self.assertFalse(verify_matrix("solve_general", coefficients, rhs, dict(expected, **update)))

    def test_shape_and_output_limits(self):
        a = matrix([[1, 0], [0, 1]])
        for b in (None, matrix([[1]]), matrix([[1, 0], [0, 1]])):
            with self.subTest(b=b), self.assertRaises(ContractError):
                compute_matrix("solve_general", a, b)
            self.assertFalse(verify_matrix("solve_general", a, b, {}))
        large = 10**128 - 1
        for a, b in (
            (matrix([[1, large], [0, 1]]), matrix([[0], [large]])),  # particular
            (matrix([[1, large, 0], [0, 1, large]]), matrix([[0], [0]])),  # kernel vector
        ):
            with self.subTest(a=a), self.assertRaises(OutputLimitError):
                compute_matrix("solve_general", a, b)
