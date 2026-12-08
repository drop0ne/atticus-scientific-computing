"""Independent point-membership benchmark for every small rational two-equation system."""
from fractions import Fraction
from itertools import product
import unittest

from asc.dev_matrix import compute_matrix, verify_matrix


def matrix(rows):
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[{"type": "integer", "value": str(x)} for x in row] for row in rows]}


def column(value):
    return tuple(Fraction(int(row[0]["numerator"]), int(row[0]["denominator"])) for row in value["values"])


class GeneralSolveBenchmark(unittest.TestCase):
    def test_every_two_by_two_system_with_unit_coefficients(self):
        # With A,b in {-1,0,1}, a unique coordinate has denominator at most 2
        # and magnitude at most 2 by Cramer's rule. An affine line through this
        # box has at least two half-grid points: set one free variable to 0 or 1.
        points = tuple(product(range(-4, 5), repeat=2))  # coordinates scaled by two
        counts = dict.fromkeys(("UNIQUE", "AFFINE", "INCONSISTENT"), 0)
        for a, b, c, d, e, f in product((-1, 0, 1), repeat=6):
            left, right = matrix([[a, b], [c, d]]), matrix([[e], [f]])
            ans = compute_matrix("solve_general", left, right)
            with self.subTest(A=(a, b, c, d), rhs=(e, f)):
                actual = {(x, y) for x, y in points if a*x + b*y == 2*e and c*x + d*y == 2*f}
                kind = "INCONSISTENT" if not actual else "UNIQUE" if len(actual) == 1 else "AFFINE"
                counts[kind] += 1
                self.assertEqual(ans["classification"], kind)
                self.assertTrue(verify_matrix("solve_general", left, right, ans))
                if actual:
                    base = tuple(2 * q for q in column(ans["particular"]))
                    basis = [column(v) for v in ans["nullspace_basis"]]
                    reported = set()
                    for point in points:
                        parameters = [point[i] for i in ans["free_columns"]]
                        member = all(point[k] == base[k] + sum(t*v[k] for t, v in zip(parameters, basis))
                                     for k in (0, 1))
                        if member:
                            reported.add(point)
                    self.assertEqual(reported, actual)
                else:
                    self.assertIsNone(ans["particular"])
                    self.assertEqual(ans["nullspace_basis"], [])
        self.assertEqual(counts, {"UNIQUE": 432, "AFFINE": 97, "INCONSISTENT": 200})
