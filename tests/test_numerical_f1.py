"""Portable tests of the native trial's dependency-free input and independent checks."""
from fractions import Fraction
import unittest

from trials.numerical_f1 import array, check_reference, fixtures, request, residual, unpack_array, unpack_tolerance, Rejected


class NumericalF1Tests(unittest.TestCase):
    def test_rounded_binary64_residual_is_nonzero(self):
        norm, scale = residual([[3, 1], [1, 2]], [1, 0], [0.4, -0.2])
        self.assertEqual(norm, Fraction(1, 2**54))
        self.assertGreater(scale, norm)
        self.assertEqual(residual([[1]], [0], [0]), (0, 0))

    def test_typed_shape_count_dtype_and_values(self):
        cases = [(array([1, True], [1]), "SHAPE"), (array([5, 1], []), "SHAPE"),
                 (array([1, 1], []), "SHAPE"), (array([1, 1], [float("nan")]), "INVALID_NUMBER"),
                 (array([1, 1], [True]), "INVALID_NUMBER"),
                 ({"dtype": "object", "shape": [1, 1], "values": ["1"]}, "ARRAY_TYPE")]
        for item, code in cases:
            with self.subTest(item=item), self.assertRaisesRegex(Rejected, "^" + code + "$"):
                unpack_array(item, 2)
        self.assertEqual(unpack_array(array([1, 1], [42]), 2), ([1, 1], [42.0]))

    def test_tolerance_cannot_widen_its_own_limit(self):
        for value in (-1, 1.01e-6, float("nan"), True, "0"):
            with self.subTest(value=value), self.assertRaisesRegex(Rejected, "^TOLERANCE$"):
                unpack_tolerance({"dtype": "float64", "value": value})
        self.assertEqual(unpack_tolerance({"dtype": "float64", "value": 0}), Fraction(0))

    def test_exact_reference_rejects_wrong_or_malformed_point(self):
        req = request([[1]], [1])
        for output in (None, [], array([1], []), array([True], [1.0]), array([1], [True]),
                       array([1], [float("inf")]), array([2], [1.0, 1.0])):
            with self.subTest(output=output):
                ref = check_reference(req, output, [1])
                self.assertEqual((ref["forward_check"], ref["error"]), ("FAIL", "INVALID_OUTPUT"))
        self.assertEqual(check_reference(req, array([1], [2.0]), [1])["forward_check"], "FAIL")
        self.assertTrue(check_reference(req, array([1], [1.0]), [1])["asc_exact_solve_verified"])

    def test_fixture_reference_coverage(self):
        names = set()
        for name, _, status, analytic in fixtures():
            self.assertNotIn(name, names)
            names.add(name)
            self.assertEqual(status == "OK", analytic is not None)
        self.assertEqual(len(names), 21)
