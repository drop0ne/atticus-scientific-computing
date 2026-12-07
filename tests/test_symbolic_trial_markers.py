"""Regression coverage for the symbolic trial's no-extras metadata policy."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from run_symbolic_trial import mandatory_dependencies

class TrialDependencyMarkerTests(unittest.TestCase):
    def setUp(self):
        self.sympy = {"name": "sympy", "version": "1.14.0"}
        self.mpmath = {"name": "mpmath", "version": "1.3.0"}

    def test_sympy_base_requirement_and_dev_extra(self):
        self.assertEqual(mandatory_dependencies(
            ['mpmath<1.4,>=1.1.0', 'pytest>=7.1.0; extra == "dev"'],
            self.sympy), ["mpmath"])

    def test_mpmath_reviewed_gmpy_extra(self):
        self.assertEqual(mandatory_dependencies(
            ['gmpy2 (>=2.1.0a4) ; (platform_python_implementation != "PyPy") and extra == \'gmpy\'',
             "pytest (>=4.6) ; extra == 'tests'"], self.mpmath), [])

    def test_other_platform_marker_rejected(self):
        with self.assertRaises(ValueError):
            mandatory_dependencies(['newdep; python_version >= "3.14"'], self.mpmath)

    def test_disjunction_not_misclassified_as_optional(self):
        with self.assertRaises(ValueError):
            mandatory_dependencies(["gmpy2>=2.1.0a4; platform_python_implementation != 'PyPy' or extra == 'gmpy'"], self.mpmath)

    def test_gmpy_marker_only_for_reviewed_package(self):
        with self.assertRaises(ValueError):
            mandatory_dependencies(["gmpy2>=2.1.0a4; platform_python_implementation != 'PyPy' and extra == 'gmpy'"], self.sympy)

if __name__ == "__main__":
    unittest.main()
