"""Four fixed exact SymPy cases and analytic oracles for the locked trial."""
from fractions import Fraction
import json

import sympy as sp


def exact_rational(value):
    """Convert a SymPy integer or rational to a stdlib Fraction without rounding."""
    if not isinstance(value, sp.Rational):
        raise ValueError(f"Expected an exact rational from SymPy, received {value!r}")
    return Fraction(int(value.p), int(value.q))


def derivative_samples(x):
    """Verify a quartic's derivative as a polynomial using four exact samples."""
    expression = (2*x - 3)**4 + x**2 / 2
    derivative = sp.Poly(sp.diff(expression, x), x)
    if derivative.domain not in (sp.ZZ, sp.QQ):
        raise ValueError(f"Expected exact rational coefficients, received {derivative.domain}")
    if derivative.degree() != 3:
        raise ValueError(f"Expected a cubic derivative, found degree {derivative.degree()}")

    def polynomial(t):
        return (2*t - 3)**4 + Fraction(t*t, 2)

    observed, expected = [], []
    for t in (-1, 0, 1, 2):
        observed.append(str(exact_rational(derivative.eval(t))))
        # Five-point centered differentiation is exact through degree four at unit spacing.
        slope = (polynomial(t-2) - 8*polynomial(t-1) + 8*polynomial(t+1) - polynomial(t+2)) / 12
        expected.append(str(slope))
    return observed, expected


def piecewise_integral(x):
    """Check the definite integral of |2x-1| on [-1, 3] by triangle areas."""
    result = sp.integrate(sp.Abs(2*x - 1), (x, -1, 3))
    area = (Fraction(3, 2)*3 + Fraction(5, 2)*5) / 2
    return str(exact_rational(result)), str(area)


def jump_limits(x):
    """Check the unequal left and right limits at the excluded point x=1."""
    expression = sp.Abs(2*x - 2) / (x - 1)
    limits = [sp.limit(expression, x, 1, dir=d) for d in ("-", "+")]
    return [str(exact_rational(value)) for value in limits], ["-2", "2"]


def admissible_roots(x):
    """Compare the complete real zero set with the numerator roots after domain filtering."""
    expression = ((x**2 - 4) * (x - 3)) / (x - 2)
    roots = sp.solveset(expression, x, domain=sp.S.Reals)
    if not isinstance(roots, sp.FiniteSet):
        raise ValueError(f"Expected a finite real solution set, received {roots!r}")
    observed = sorted(exact_rational(root) for root in roots)
    # The numerator factors as (x+2)(x-2)(x-3); the denominator excludes 2.
    return [str(root) for root in observed], ["-2", "3"]


def main():
    """Emit four exact observed/expected pairs; a mismatch or invalid type fails the trial."""
    x = sp.Symbol("x", real=True)
    cases = []
    for case in (derivative_samples, piecewise_integral, jump_limits, admissible_roots):
        observed, expected = case(x)
        cases.append({"case": case.__name__, "observed": observed, "expected": expected,
                      "status": "PASS" if observed == expected else "FAIL"})
    print(json.dumps({"trial": "ASC-SYMBOLIC-CALCULUS-001", "sympy": sp.__version__,
                      "scope": "four fixed exact cases", "cases": cases}, sort_keys=True))
    if any(case["status"] != "PASS" for case in cases):
        raise SystemExit("A symbolic result disagreed with its independent reference")


if __name__ == "__main__":
    main()
