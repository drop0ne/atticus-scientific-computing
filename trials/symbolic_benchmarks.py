"""Fixed analytic fixtures; not a public solver or parser interface."""
from decimal import Decimal, localcontext
import unittest

import mpmath as mp
import sympy as sp
from sympy.matrices.exceptions import NonInvertibleMatrixError

class SymbolicTrial(unittest.TestCase):
    def test_package_versions(self):
        self.assertEqual(sp.__version__, "1.14.0")
        self.assertEqual(mp.__version__, "1.3.0")

    def test_rational(self):
        self.assertEqual(sp.Rational(1, 6) + sp.Rational(1, 4), sp.Rational(5, 12))

    def test_factorization(self):
        x = sp.Symbol("x")
        self.assertEqual(sp.factor(x**2 - 5*x + 6), (x - 2)*(x - 3))

    def test_derivative(self):
        x = sp.Symbol("x")
        self.assertEqual(sp.diff(3*x**3 - 2*x + 7, x), 9*x**2 - 2)

    def test_definite_integral(self):
        x = sp.Symbol("x", real=True)
        self.assertEqual(sp.integrate(x**4, (x, 0, 1)), sp.Rational(1, 5))

    def test_limit(self):
        x = sp.Symbol("x", real=True)
        self.assertEqual(sp.limit(sp.sin(x)/x, x, 0), 1)

    def test_quadratic_roots(self):
        x = sp.Symbol("x", real=True)
        self.assertEqual(sp.solveset(x**2 - 5*x + 6, x, domain=sp.S.Reals), sp.FiniteSet(2, 3))

    def test_matrix(self):
        a = sp.Matrix([[2, 1], [1, 1]])
        self.assertEqual(a.det(), 1)
        self.assertEqual(a.inv(), sp.Matrix([[1, -1], [-1, 2]]))

    def test_singular_matrix(self):
        with self.assertRaises(NonInvertibleMatrixError):
            sp.Matrix([[1, 2], [2, 4]]).inv()

    def test_high_precision_sqrt(self):
        with mp.workdps(90), localcontext() as context:
            context.prec = 85
            expected = Decimal(2).sqrt()
            observed = Decimal(mp.nstr(mp.sqrt(2), 85))
            self.assertLess(abs(observed - expected), Decimal("1e-80"))

    def test_high_precision_quadrature(self):
        with mp.workdps(80):
            self.assertLess(abs(mp.quad(lambda x: x**4, [0, 1]) - mp.mpf(1)/5), mp.mpf("1e-65"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
