"""Exact oriented definite integrals of bounded univariate rational polynomials."""
from fractions import Fraction
from math import lcm

from .contracts import ContractError
from .dev_polynomial import _coefficients, _encode, _pair


def integrate_definite(a, lower, upper):
    """Integrate a dimensionless degree-at-most-32 polynomial between exact scalar bounds.

    Inputs use the existing canonical integer, rational and polynomial encodings.
    The returned rational is reduced before applying the 128-digit component limit.
    Malformed inputs raise ContractError; oversized results raise OutputLimitError.
    """
    terms = _coefficients(a)
    left, right = Fraction(*_pair(lower)), Fraction(*_pair(upper))
    if left == right:
        return _encode(Fraction(0))

    # Evaluate the primitive at both endpoints with Horner's rule. Its degree
    # may be 33; only the difference of endpoint values crosses the wire.
    at_left = at_right = Fraction(0)
    for power in range(len(terms), 0, -1):
        numerator, denominator = terms[power - 1]
        coefficient = Fraction(numerator, power * denominator)
        at_left = at_left * left + coefficient
        at_right = at_right * right + coefficient
    return _encode(at_right * right - at_left * left)


def verify_definite_integral(a, lower, upper, output):
    """Prove the proposed canonical rational by clearing denominators in the monomial moments."""
    try:
        terms = _coefficients(a)
        lo_n, lo_d = _pair(lower)
        hi_n, hi_d = _pair(upper)
        out_n, out_d = _pair(output, rational_only=True)
    except ContractError:
        return False

    # Write the endpoints as L/s and H/s. Multiplying the integral by
    # t*s^m clears every denominator (m=degree+1, t=lcm(k*d[k-1])).
    endpoint_scale = lcm(lo_d, hi_d)
    left = lo_n * (endpoint_scale // lo_d)
    right = hi_n * (endpoint_scale // hi_d)
    order = len(terms)
    coefficient_scale = lcm(*(k * d for k, (_, d) in enumerate(terms, start=1)))
    scaled_sum = sum(n * (coefficient_scale // (k * d)) * (right**k - left**k) * endpoint_scale**(order-k)
                     for k, (n, d) in enumerate(terms, start=1))
    return out_n * coefficient_scale * endpoint_scale**order == out_d * scaled_sum
