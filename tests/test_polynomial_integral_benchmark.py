"""Independent normalization, derivative and falsification benchmark for Q[x]."""
from fractions import Fraction
from itertools import product
from random import Random
import unittest

from asc.dev_polynomial import compute_polynomial, verify_polynomial


def rational(value):
    return {"type": "rational", "numerator": str(value.numerator), "denominator": str(value.denominator)}


def polynomials():
    """Enumerate small canonical inputs, then sample three per degree with a fixed seed."""
    alphabet = tuple(map(Fraction, ("-1", "0", "1/2", "1", "3/2")))
    for size in range(1, 6):
        for terms in product(alphabet, repeat=size):
            if size == 1 or terms[-1]:
                yield "exhaustive", terms, range(size)

    rng = Random(20261208)
    for degree in range(5, 32):
        points = tuple(Fraction(x - 3, 5) for x in range(degree + 1))
        for _ in range(3):
            terms = [Fraction(rng.randint(-99, 99), rng.randint(1, 19)) for _ in range(degree + 1)]
            terms[-1] = terms[-1] or Fraction(1)
            yield "seeded", terms, points


def value_at(terms, x):
    result = 0
    for coefficient in reversed(terms):
        result = result * x + coefficient
    return result


def slope_at(terms, x):
    """Differentiate Horner's recurrence at a point, independently of ASC."""
    slope = value = 0
    for coefficient in reversed(terms):
        slope, value = slope * x + value, value * x + coefficient
    return slope


class PolynomialIntegralBenchmark(unittest.TestCase):
    def test_normalized_primitive_at_degree_plus_one_points(self):
        counts = {"exhaustive": 0, "seeded": 0, "evaluations": 0, "rejected": 0}
        zero, one = rational(0), rational(1)
        for group, terms, points in polynomials():
            counts[group] += 1
            source = {"type": "polynomial", "coefficients": list(map(rational, terms))}
            primitive = compute_polynomial("integrate", source)
            wire = primitive["coefficients"]
            decoded = [Fraction(int(t["numerator"]), int(t["denominator"])) for t in wire]
            self.assertTrue(verify_polynomial("integrate", source, None, primitive), terms)
            self.assertEqual(wire[0], zero, terms)
            self.assertEqual(len(decoded), len(terms) + 1 if any(terms) else 1, terms)
            for x in points:
                self.assertEqual(slope_at(decoded, x), value_at(terms, x), (terms, x))
                counts["evaluations"] += 1

            # Wrong constant, redundant zero, integer alias, and spurious leading term.
            for candidate in ([one, *wire[1:]], [*wire, zero],
                              [{"type": "integer", "value": "0"}, *wire[1:]], [*wire, one]):
                self.assertFalse(verify_polynomial("integrate", source, None,
                                                   {"type": "polynomial", "coefficients": candidate}), terms)
                counts["rejected"] += 1
        self.assertEqual(counts, {"exhaustive": 3125, "seeded": 81,
                                  "evaluations": 16384, "rejected": 12824})
