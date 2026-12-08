"""Revisioned inconsistency certificates over bounded exact rational matrices."""
from copy import deepcopy
from fractions import Fraction
import unittest
from unittest.mock import patch

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.dev_matrix import compute_matrix, verify_matrix
from tests.test_dev_matrix import integer, matrix


OP = "solve_general"
FIELD = "inconsistency_witness"


class MatrixWitnessTests(unittest.TestCase):
    def test_witness_with_row_swap_and_nonsquare_shape(self):
        a = matrix([[0, Fraction(1, 2)], [0, 1], [2, 0]])
        b = matrix([[1], [3], [5]])
        result = compute_matrix(OP, a, b, revision="2")
        self.assertEqual((result["classification"], result["rank"], result["augmented_rank"]), ("INCONSISTENT", 2, 3))
        self.assertEqual(result[FIELD], matrix([[-2], [1], [0]]))
        with patch("asc.dev_matrix._eliminate", side_effect=AssertionError("verifier invoked elimination")):
            self.assertTrue(verify_matrix(OP, a, b, result, revision="2"))
        for bad in (None, matrix([[1], [0], [0]]), matrix([[-4], [2], [0]]),
                    matrix([[-2, 1, 0]]), matrix([[-2], [1]])):
            with self.subTest(value=bad):
                self.assertFalse(verify_matrix(OP, a, b, {**result, FIELD: bad}, revision="2"))
        for noncanonical in (integer(-2), {"type": "rational", "numerator": "-4", "denominator": "2"}):
            changed = deepcopy(result)
            changed[FIELD]["values"][0][0] = noncanonical
            self.assertFalse(verify_matrix(OP, a, b, changed, revision="2"))
        self.assertFalse(verify_matrix(OP, a, b, {**result, "rank": 1}, revision="2"))

    def test_distinct_valid_certificates_and_normalization(self):
        a, b = matrix([[0, 0]] * 3), matrix([[2], [4], [-1]])
        result = compute_matrix(OP, a, b, revision="2")
        self.assertEqual(result[FIELD], matrix([[Fraction(1, 2)], [0], [0]]))
        for weights in ((0, Fraction(1, 4), 0), (0, 0, -1)):
            candidate = {**result, FIELD: matrix([[w] for w in weights])}
            self.assertTrue(verify_matrix(OP, a, b, candidate, revision="2"))
        for weights in ((0, 0, 0), (1, 0, 0)):
            candidate = {**result, FIELD: matrix([[w] for w in weights])}
            self.assertFalse(verify_matrix(OP, a, b, candidate, revision="2"))

    def test_consistent_results_and_cross_revision_wire_shapes(self):
        for a, b, classification in (([[1, 0], [0, 2]], [[2], [3]], "UNIQUE"),
                                     ([[1, 2]], [[3]], "AFFINE"), ([[0]], [[1]], "INCONSISTENT")):
            a, b = matrix(a), matrix(b)
            v1 = compute_matrix(OP, a, b)
            self.assertEqual(v1, compute_matrix(OP, a, b, revision="1"))
            self.assertNotIn(FIELD, v1)
            v2 = compute_matrix(OP, a, b, revision="2")
            self.assertEqual(v2["classification"], classification)
            self.assertEqual({k: v for k, v in v2.items() if k != FIELD}, v1)
            self.assertTrue(verify_matrix(OP, a, b, v1))
            self.assertFalse(verify_matrix(OP, a, b, v1, revision="2"))
            self.assertFalse(verify_matrix(OP, a, b, v2))
            self.assertTrue(verify_matrix(OP, a, b, v2, revision="2"))
            if classification != "INCONSISTENT":
                self.assertIsNone(v2[FIELD])
                self.assertFalse(verify_matrix(OP, a, b, {**v2, FIELD: matrix([[1]] * a["rows"])}, revision="2"))
        for op, revision in ((OP, "3"), (OP, 2), ("rank", "2")):
            with self.subTest(op=op, revision=revision), self.assertRaises(ContractError):
                compute_matrix(op, a, b, revision=revision)
            self.assertFalse(verify_matrix(op, a, b, v2, revision=revision))

    def test_boundary_and_unencodable_normalized_certificate(self):
        maximum = 10**128 - 1
        a, b = matrix([[0]]), matrix([[Fraction(1, maximum)]])
        result = compute_matrix(OP, a, b, revision="2")
        self.assertEqual(result[FIELD], matrix([[maximum]]))
        self.assertTrue(verify_matrix(OP, a, b, result, revision="2"))
        # The only normalized certificate is (-M(M-1), M(M-1)).
        a, b = matrix([[1], [1]]), matrix([[Fraction(1, maximum)], [Fraction(1, maximum - 1)]])
        self.assertEqual(compute_matrix(OP, a, b)["classification"], "INCONSISTENT")
        with self.assertRaises(OutputLimitError) as error:
            compute_matrix(OP, a, b, revision="2")
        self.assertEqual(error.exception.code, "OUTPUT_LIMIT_EXCEEDED")

    def test_contradictions_across_all_sixteen_shapes_against_original_dot_products(self):
        for m in range(1, 5):
            for n in range(1, 5):
                with self.subTest(m=m, n=n):
                    coefficients = [[Fraction((i+1)*(j+1), i+j+2) for j in range(n)] for i in range(m-1)]
                    rhs = [sum((j+1)*c for j, c in enumerate(row)) for row in coefficients]
                    # Append a dependent equation with a displaced RHS.
                    coefficients.append([sum((r+1)*coefficients[r][j] for r in range(m-1)) for j in range(n)])
                    rhs.append(sum((r+1)*rhs[r] for r in range(m-1)) + Fraction(-3, 7))
                    a, b = matrix(coefficients), matrix([[v] for v in rhs])
                    result = compute_matrix(OP, a, b, revision="2")
                    self.assertTrue(verify_matrix(OP, a, b, result, revision="2"))
                    wire = [row[0] for row in result[FIELD]["values"]]
                    weights = [Fraction(int(v["numerator"]), int(v["denominator"])) for v in wire]
                    self.assertEqual(len(weights), m)
                    for col in zip(*coefficients):
                        self.assertEqual(sum(v*c for v, c in zip(weights, col)), 0)
                    self.assertEqual(sum(v*c for v, c in zip(weights, rhs)), 1)
