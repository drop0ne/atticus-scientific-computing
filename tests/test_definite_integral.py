"""Check exact oriented integration with independent identities and hard output boundaries."""
from fractions import Fraction
from itertools import product
from math import comb
import unittest
from unittest.mock import patch

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.dev_definite_integral import integrate_definite, verify_definite_integral
from tests.test_dev_polynomial import coefficients, integer, poly, rational


def wire(value):
    q = Fraction(value)
    return rational(q.numerator, q.denominator)


class DefiniteIntegralTests(unittest.TestCase):
    def check(self, polynomial, lo, hi, exact):
        proposed = wire(exact)
        self.assertEqual(integrate_definite(polynomial, lo, hi), proposed)
        self.assertTrue(verify_definite_integral(polynomial, lo, hi, proposed))
        self.assertFalse(verify_definite_integral(polynomial, lo, hi, wire(Fraction(exact) + 1)))

    def test_translated_powers_over_rational_interval_through_degree_limit(self):
        left, right = Fraction(1, 2), Fraction(5, 3)
        for degree in range(33):
            with self.subTest(degree=degree):
                terms = [wire(comb(degree, k) * (-left)**(degree - k)) for k in range(degree + 1)]
                self.check(poly(*terms), wire(left), wire(right), (right - left)**(degree + 1) / (degree + 1))

    def test_orientation_linearity_and_degree_32(self):
        x32 = coefficients(*([0] * 32 + [1]))
        self.check(x32, integer(0), integer(1), Fraction(1, 33))
        self.check(x32, integer(1), integer(-1), Fraction(-2, 33))
        self.check(x32, integer(2), integer(2), 0)
        self.check(coefficients(0), rational(-1, 2), integer(3), 0)
        # Direct subtraction of endpoint values of -2x/5 + x^3/2.
        self.check(poly(rational(-2, 5), integer(0), rational(3, 2)),
                   rational(-1, 2), rational(3, 2), Fraction(19, 20))

    def test_all_small_cubics_match_the_exact_simpson_identity(self):
        for values in product((-1, 0, 1), repeat=4):
            terms = list(values)
            while len(terms) > 1 and not terms[-1]:
                terms.pop()
            p = coefficients(*terms)
            def at(x):
                return sum(c * x**i for i, c in enumerate(terms))
            for lo, hi in ((Fraction(-2, 3), Fraction(5, 4)), (Fraction(5, 7), Fraction(-1, 3))):
                exact = (hi-lo) * (at(lo) + 4*at((lo+hi)/2) + at(hi)) / 6
                with self.subTest(values=values, lo=lo, hi=hi):
                    self.check(p, wire(lo), wire(hi), exact)

    def test_reduction_occurs_after_endpoint_subtraction(self):
        large = 10**90
        # Each primitive value has 180 or more digits, while the difference fits.
        self.check(coefficients(0, 1), integer(large), integer(large+1), Fraction(2*large+1, 2))
        # The primitive itself has an unrepresentable coefficient 1/(2*limit).
        limit = 10**128 - 1
        self.check(poly(integer(0), rational(1, limit)), integer(0), integer(2), Fraction(2, limit))
        # Symmetric odd integrand with enormous, identical nonzero primitive values.
        self.check(coefficients(*([0] * 31 + [1])), integer(-limit), integer(limit), 0)
        self.check(coefficients(limit), integer(0), integer(1), limit)

    def test_oversized_reduced_component_gives_no_bounded_candidate(self):
        largest = 10**128 - 1
        for p, lo, hi in ((coefficients(largest), integer(0), integer(2)),
                          (poly(integer(0), rational(1, largest)), integer(0), integer(1))):
            with self.subTest(p=p), self.assertRaises(OutputLimitError) as caught:
                integrate_definite(p, lo, hi)
            self.assertEqual(caught.exception.code, "OUTPUT_LIMIT_EXCEEDED")
            self.assertFalse(verify_definite_integral(p, lo, hi, rational(largest)))

    def test_malformed_shapes_and_false_scalar_encodings_are_rejected(self):
        p = coefficients(1)
        for bad in (None, integer("-0"), rational(2, 4), rational(1, -2), rational(1, 0),
                    rational("1"*129), dict(rational(1), extra=0), coefficients(1)):
            for lo, hi in ((integer(0), bad), (bad, integer(0))):
                with self.subTest(bad=bad), self.assertRaises(ContractError):
                    integrate_definite(p, lo, hi)
                self.assertFalse(verify_definite_integral(p, lo, hi, rational(0)))
        for bad in (None, poly(), coefficients(0, 0), coefficients(*([0]*33+[1]))):
            with self.assertRaises(ContractError):
                integrate_definite(bad, integer(1), integer(1))
            self.assertFalse(verify_definite_integral(bad, integer(1), integer(1), rational(0)))
        for bad in (integer(1), rational(2, 2), rational(1, 0), None, poly(rational(1))):
            self.assertFalse(verify_definite_integral(p, integer(0), integer(1), bad))

    def test_verifier_uses_integer_moments_without_running_the_producer(self):
        args = (coefficients(0, 1), rational(-1, 2), rational(3, 2))
        with (patch("asc.dev_definite_integral.integrate_definite", side_effect=AssertionError),
              patch("asc.dev_definite_integral.Fraction", side_effect=AssertionError)):
            self.assertTrue(verify_definite_integral(*args, rational(1)))
            self.assertFalse(verify_definite_integral(*args, rational(1, 2)))
