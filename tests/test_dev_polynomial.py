"""Exact Q[x] examples, metamorphic relations and verifier falsification."""
import unittest

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.dev_polynomial import MAX_DEGREE, compute_polynomial, verify_polynomial


def integer(value):
    return {"type": "integer", "value": str(value)}


def rational(n, d=1):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}


def poly(*terms):
    return {"type": "polynomial", "coefficients": list(terms)}


def coefficients(*values):
    return poly(*(rational(n) for n in values))


class PolynomialTests(unittest.TestCase):
    def checked(self, operation, a, b=None):
        value = compute_polynomial(operation, a, b)
        self.assertTrue(verify_polynomial(operation, a, b, value))
        return value

    def test_analytic_results(self):
        a, b = poly(rational(1, 2), rational(-2, 3)), poly(integer(-3), integer(2))
        cases = [
            ("add", a, b, poly(rational(-5, 2), rational(4, 3))),
            ("subtract", a, b, poly(rational(7, 2), rational(-8, 3))),
            ("multiply", a, b, poly(rational(-3, 2), rational(3), rational(-4, 3))),
            ("differentiate", a, None, poly(rational(-2, 3))),
            ("evaluate", a, rational(-3, 2), rational(3, 2)),
        ]
        for operation, left, right, expected in cases:
            with self.subTest(operation=operation):
                self.assertEqual(self.checked(operation, left, right), expected)

    def test_degree_reduction_and_zero(self):
        zero, p = coefficients(0), coefficients(1, 0, -7)
        for op, a, b in (("subtract", p, p), ("multiply", p, zero),
                         ("differentiate", coefficients(8), None), ("differentiate", zero, None)):
            self.assertEqual(self.checked(op, a, b), zero)
        self.assertEqual(self.checked("add", p, coefficients(2, 0, 7)), coefficients(3))
        self.assertEqual(self.checked("evaluate", p, integer(0)), rational(1))
        self.assertEqual(self.checked("evaluate", zero, integer(-4)), rational(0))

    def test_exact_identities(self):
        values = [coefficients(1, -2), poly(rational(-2, 3), rational(1, 2), rational(5, 6)),
                  coefficients(-3), coefficients(0)]
        for a in values:
            for b in values:
                with self.subTest(a=a,b=b):
                    product = self.checked("multiply", a, b)
                    self.assertEqual(product, self.checked("multiply", b, a))
                    self.assertEqual(self.checked("subtract", self.checked("add", a, b), b), a)
                    lhs = self.checked("differentiate", product)
                    rhs = self.checked("add", self.checked("multiply", self.checked("differentiate", a), b),
                                       self.checked("multiply", a, self.checked("differentiate", b)))
                    self.assertEqual(lhs, rhs)

    def test_degree_boundary(self):
        x = coefficients(0, 1)
        monomial = coefficients(*([0] * MAX_DEGREE + [1]))
        self.assertEqual(self.checked("multiply", monomial, coefficients(1)), monomial)
        self.assertEqual(self.checked("differentiate", monomial), coefficients(*([0] * (MAX_DEGREE-1) + [MAX_DEGREE])))
        with self.assertRaises(OutputLimitError):
            compute_polynomial("multiply", monomial, x)
        self.assertFalse(verify_polynomial("multiply", monomial, x, monomial))
        beyond_input = poly(*([integer(0)] * (MAX_DEGREE + 1) + [integer(1)]))
        with self.assertRaises(ContractError):
            compute_polynomial("add", beyond_input, x)

    def test_magnitude_boundary_and_reduction(self):
        largest = 10**128 - 1
        a = poly(rational(largest, largest-1))
        self.assertEqual(self.checked("multiply", a, poly(rational(largest-1, largest))), coefficients(1))
        self.assertEqual(self.checked("multiply", coefficients(largest, largest), coefficients(1, -1)),
                         coefficients(largest, 0, -largest))
        for op, a, b in [
            ("add", coefficients(largest), coefficients(1)),
            ("subtract", coefficients(-largest), coefficients(1)),
            ("multiply", poly(rational(1, largest)), poly(rational(1, largest))),
            ("differentiate", coefficients(0, 0, largest), None),
            ("evaluate", coefficients(0, 0, 1), integer(largest)),
        ]:
            with self.subTest(op=op), self.assertRaises(OutputLimitError) as caught:
                compute_polynomial(op, a, b)
            self.assertEqual(caught.exception.code, "OUTPUT_LIMIT_EXCEEDED")

    def test_input_and_output_domains(self):
        a = coefficients(1, 2)
        for bad in [
            None, {}, poly(), coefficients(0, 0), poly(rational(2, 4)), poly(rational(1, -1)),
            poly(integer("01")), poly(integer(10**128)), poly(a), {**a, "symbol":"x"},
            {"type":"polynomial", "coefficients":tuple(a["coefficients"])},
        ]:
            with self.subTest(bad=bad):
                with self.assertRaises(ContractError):
                    compute_polynomial("add", bad, a)
                self.assertFalse(verify_polynomial("add", bad, a, a))
        for op, a, b in [("differentiate", a, a), ("add", a, None),
                         ("evaluate", a, a), ("divide", a, a)]:
            with self.assertRaises(ContractError):
                compute_polynomial(op, a, b)
            self.assertFalse(verify_polynomial(op, a, b, a))
        self.assertFalse(verify_polynomial("evaluate", coefficients(3), integer(-3), integer(3)))
        self.assertFalse(verify_polynomial("add", coefficients(3), coefficients(0), poly(integer(3))))

    def test_perturbed_result_that_agrees_at_first_three_points(self):
        # q - p = x(x - 1)(x - 2). Testing just 0, 1 and 2 would falsely pass.
        p, q = coefficients(0, 0, 0, 1), coefficients(0, 2, -3, 2)
        self.assertFalse(verify_polynomial("add", p, coefficients(0), q))
        self.assertFalse(verify_polynomial("differentiate", coefficients(7, 1), None, coefficients(1, 1)))
        self.assertFalse(verify_polynomial("evaluate", p, rational(1, 2), rational(1, 4)))
