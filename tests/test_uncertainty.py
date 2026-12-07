"""Synthetic affine uncertainty and covariance checks; no external data."""
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.uncertainty import validate_affine_uncertainty_fixture

def integer(n):
    return {"type": "integer", "value": str(n)}

def rational(n, d):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}

def ref(name):
    return {"source_id": name, "edition": "synthetic v1",
            "sha256": hashlib.sha256(name.encode("ascii")).hexdigest()}

def item(name, value=2, coefficient=1, uncertainty=1):
    return {"id": name, "value": integer(value), "coefficient": integer(coefficient),
            "uncertainty_kind": "STANDARD_UNCERTAINTY",
            "standard_uncertainty": integer(uncertainty)}

def fixture():
    return {"schema_version": "0.1", "record_scope": "SYNTHETIC_FIXTURE",
            "check_id": "fixture.covariance", "revision": "1", "status": "PASS",
            "target": "synthetic linear combination", "regime": "common linear-scale unit",
            "method": "exact affine variance", "assumptions": ["Declared joint covariance and deterministic offset."],
            "reference": ref("model"), "evidence": [ref("matrix")],
            "limitations": ["Synthetic values only."], "criterion": "AFFINE_COVARIANCE_CONSISTENCY",
            "unit": "m", "offset": integer(1),
            "inputs": [item("x"), item("y", value=3)],
            "covariance": [[integer(1), rational(1,2)], [rational(1,2), integer(1)]],
            "covariance_basis": "Explicit synthetic joint covariance.",
            "claimed_variance": integer(3)}

class UncertaintyTests(unittest.TestCase):
    def test_correlated_sum_exact_variance(self):
        r = validate_affine_uncertainty_fixture(fixture())
        self.assertEqual(r["nominal_value"], "6/1")
        self.assertEqual(r["variance"], "3/1")
        self.assertEqual(r["standard_uncertainty"], {"kind":"SQRT_RATIONAL","radicand":"3/1"})
        self.assertFalse(r["independence_inferred"])
        self.assertFalse(r["covariance_authenticated"])

    def test_difference_retains_covariance_sign(self):
        obj = fixture()
        obj["inputs"][1]["coefficient"] = integer(-1)
        obj["claimed_variance"] = integer(1)
        r = validate_affine_uncertainty_fixture(obj)
        self.assertEqual(r["nominal_value"], "0/1")
        self.assertEqual(r["standard_uncertainty"], {"kind":"RATIONAL","value":"1/1"})

    def test_explicit_zero_off_diagonal(self):
        obj = fixture()
        obj["covariance"] = [[integer(1), integer(0)], [integer(0), integer(1)]]
        obj["claimed_variance"] = integer(2)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["variance"], "2/1")

    def test_perfect_correlation_singular_psd(self):
        obj = fixture()
        obj["covariance"] = [[integer(1), integer(1)], [integer(1), integer(1)]]
        obj["claimed_variance"] = integer(4)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["standard_uncertainty"]["value"], "2/1")
        obj["inputs"][1]["coefficient"] = integer(-1)
        obj["claimed_variance"] = integer(0)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["variance"], "0/1")

    def test_perfect_anticorrelation(self):
        obj = fixture()
        obj["covariance"] = [[integer(1), integer(-1)], [integer(-1), integer(1)]]
        obj["claimed_variance"] = integer(0)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["variance"], "0/1")

    def test_exact_input_requires_zero_covariance(self):
        obj = fixture()
        obj["inputs"][0].update(uncertainty_kind="DEFINITION_EXACT", standard_uncertainty=integer(0))
        obj["covariance"] = [[integer(0), integer(0)], [integer(0), integer(1)]]
        obj["claimed_variance"] = integer(1)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["variance"], "1/1")
        obj["covariance"][0][1] = obj["covariance"][1][0] = rational(1,2)
        with self.assertRaises(ContractError):
            validate_affine_uncertainty_fixture(obj)

    def test_missing_covariance_is_unknown(self):
        obj = fixture()
        obj.update(status="UNKNOWN", covariance=None, claimed_variance=None)
        r = validate_affine_uncertainty_fixture(obj)
        self.assertIsNone(r["variance"])
        self.assertIsNone(r["standard_uncertainty"])
        obj["status"] = "PASS"
        with self.assertRaises(ContractError):
            validate_affine_uncertainty_fixture(obj)

    def test_unknown_uncertainty_with_matrix_rejected(self):
        obj = fixture()
        obj["inputs"][0].update(uncertainty_kind="UNKNOWN", standard_uncertainty=None)
        with self.assertRaises(ContractError):
            validate_affine_uncertainty_fixture(obj)
        obj.update(status="UNKNOWN", covariance=None, claimed_variance=None)
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["status"], "UNKNOWN")

    def test_asymmetric_diagonal_and_shape_rejected(self):
        for matrix in ([[integer(1),integer(1)],[integer(0),integer(1)]],
                       [[integer(2),integer(0)],[integer(0),integer(1)]],
                       [[integer(1)]], [[integer(1),None],[None,integer(1)]]):
            obj = fixture()
            obj["covariance"] = matrix
            with self.subTest(matrix=matrix), self.assertRaises(ContractError):
                validate_affine_uncertainty_fixture(obj)

    def test_pairwise_plausible_but_indefinite_matrix(self):
        obj = fixture()
        obj["inputs"].append(item("z"))
        # All pairwise correlations lie in [-1,1], but the joint matrix
        # has a negative eigenvalue.
        obj["covariance"] = [[integer(1) if i == j else rational(-3,4)
                              for j in range(3)] for i in range(3)]
        with self.assertRaises(ContractError):
            validate_affine_uncertainty_fixture(obj)

    def test_fractional_uncertainty_and_weight(self):
        obj = fixture()
        obj["inputs"] = [item("x")]
        obj["inputs"][0]["standard_uncertainty"] = rational(1,2)
        obj["inputs"][0]["coefficient"] = rational(-3,2)
        obj["covariance"] = [[rational(1,4)]]
        obj["claimed_variance"] = rational(9,16)
        r = validate_affine_uncertainty_fixture(obj)
        self.assertEqual(r["variance"], "9/16")
        self.assertEqual(r["standard_uncertainty"]["value"], "3/4")

    def test_claimed_variance_false_pass_rejected(self):
        obj = fixture()
        obj["claimed_variance"] = integer(2)
        with self.assertRaises(ContractError):
            validate_affine_uncertainty_fixture(obj)
        obj["status"] = "FAIL"
        self.assertEqual(validate_affine_uncertainty_fixture(obj)["status"], "FAIL")

    def test_negative_uncertainty_and_false_exactness(self):
        for kind, value in (("STANDARD_UNCERTAINTY", -1), ("DEFINITION_EXACT", 1)):
            obj = fixture()
            obj["inputs"][0].update(uncertainty_kind=kind, standard_uncertainty=integer(value))
            with self.assertRaises(ContractError):
                validate_affine_uncertainty_fixture(obj)

    def test_duplicate_missing_basis_bounds_and_scope(self):
        for change in ("duplicate", "empty", "oversized", "basis", "scope", "extra"):
            obj = fixture()
            if change == "duplicate":
                obj["inputs"][1]["id"] = "x"
            elif change == "empty":
                obj["inputs"] = []
            elif change == "oversized":
                obj["inputs"] = [item("x"+str(i)) for i in range(9)]
            elif change == "basis":
                obj["covariance_basis"] = ""
            elif change == "scope":
                obj["record_scope"] = "PRODUCTION"
            else:
                obj["assume_independent"] = True
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_affine_uncertainty_fixture(obj)
