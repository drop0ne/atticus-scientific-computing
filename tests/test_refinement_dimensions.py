"""Bounded synthetic verification checks; no real solver or physical data."""
import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.verification import BASE_DIMENSIONS, validate_dimension_fixture, validate_refinement_fixture

def integer(n):
    return {"type": "integer", "value": str(n)}

def rational(n, d):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}

def ref(name):
    return {"source_id": name, "edition": "synthetic fixture v1",
            "sha256": hashlib.sha256(name.encode("utf-8")).hexdigest()}

def common():
    return {"schema_version": "0.1", "record_scope": "SYNTHETIC_FIXTURE",
            "check_id": "fixture.advanced", "revision": "1", "status": "PASS",
            "target": "synthetic example", "regime": "stated fixture domain",
            "assumptions": ["Supplied values and dimensions are synthetic declarations."],
            "reference": ref("reference"), "evidence": [ref("observations")],
            "method": "exact arithmetic comparison",
            "limitations": ["No physical observations or external source verification."]}

def refinement():
    return {**common(), "criterion": "FINITE_REFERENCE_ERROR_CONTRACTION",
            "unit": "dimensionless", "step_unit": "dimensionless",
            "precision": "exact encoded samples", "reference_value": integer(1),
            "refinement_ratio": integer(2), "maximum_error_ratio": rational(1, 4),
            "absolute_tolerance": rational(1, 64), "tolerance_rationale": "synthetic threshold",
            "levels": [{"step": integer(1), "observed": integer(2)},
                       {"step": rational(1, 2), "observed": rational(5, 4)},
                       {"step": rational(1, 4), "observed": rational(17, 16)},
                       {"step": rational(1, 8), "observed": rational(65, 64)}]}

def dims(**exponents):
    return {key: exponents.get(key, 0) for key in BASE_DIMENSIONS}

def factor(name, dimensions, power=1):
    return {"quantity": name, "dimensions": dimensions, "power": power}

def term(*factors):
    return {"factors": list(factors)}

def equation():
    # F = m a: only dimensions are being checked.
    return {**common(), "criterion": "DECLARED_DIMENSION_HOMOGENEITY",
            "lhs_terms": [term(factor("F", dims(L=1, M=1, T=-2)))],
            "rhs_terms": [term(factor("m", dims(M=1)), factor("a", dims(L=1, T=-2)))]}

class RefinementTests(unittest.TestCase):
    def test_finite_contraction_at_tolerance_boundary(self):
        result = validate_refinement_fixture(refinement())
        self.assertEqual(result["absolute_errors"], ["1/1", "1/4", "1/16", "1/64"])
        self.assertTrue(result["contraction_pass"])
        self.assertTrue(result["final_tolerance_pass"])
        self.assertFalse(result["asymptotic_convergence_proved"])
        self.assertFalse(result["reference_authenticated"])

    def test_contraction_failure_even_with_final_tolerance(self):
        obj = refinement()
        obj["levels"][1]["observed"] = rational(3, 2)
        obj["status"] = "FAIL"
        result = validate_refinement_fixture(obj)
        self.assertFalse(result["contraction_pass"])
        self.assertTrue(result["final_tolerance_pass"])

    def test_contraction_alone_not_enough(self):
        obj = refinement()
        obj.update(absolute_tolerance=rational(1, 128), status="FAIL")
        result = validate_refinement_fixture(obj)
        self.assertTrue(result["contraction_pass"])
        self.assertFalse(result["final_tolerance_pass"])

    def test_zero_error_stays_zero(self):
        obj = refinement()
        for level in obj["levels"]:
            level["observed"] = integer(1)
        self.assertEqual(validate_refinement_fixture(obj)["absolute_errors"], ["0/1"] * 4)

    def test_plateau_fails(self):
        obj = refinement()
        for level in obj["levels"]:
            level["observed"] = integer(2)
        obj["status"] = "FAIL"
        self.assertFalse(validate_refinement_fixture(obj)["contraction_pass"])

    def test_invalid_ratio_and_contraction_parameters(self):
        for key, value in (("refinement_ratio", integer(1)), ("maximum_error_ratio", integer(0)),
                           ("maximum_error_ratio", integer(1)), ("absolute_tolerance", integer(-1))):
            obj = refinement()
            obj[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ContractError):
                validate_refinement_fixture(obj)

    def test_step_sequence_rejected(self):
        for step in (integer(0), integer(-1), integer(1), rational(1, 3)):
            obj = refinement()
            obj["levels"][1]["step"] = step
            with self.subTest(step=step), self.assertRaises(ContractError):
                validate_refinement_fixture(obj)

    def test_level_count_and_shape(self):
        for levels in ([], refinement()["levels"][:2], refinement()["levels"] * 5):
            obj = refinement()
            obj["levels"] = levels
            with self.assertRaises(ContractError):
                validate_refinement_fixture(obj)

    def test_false_claim_rejected(self):
        obj = refinement()
        obj["status"] = "FAIL"
        with self.assertRaises(ContractError):
            validate_refinement_fixture(obj)

    def test_requires_reference_assumptions_and_synthetic_scope(self):
        for key, value in (("reference", None), ("evidence", []), ("assumptions", []),
                           ("record_scope", "PRODUCTION"), ("status", "UNKNOWN")):
            obj = refinement()
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_refinement_fixture(obj)

class DimensionTests(unittest.TestCase):
    def test_force_dimensions(self):
        result = validate_dimension_fixture(equation())
        self.assertEqual(result["lhs_dimensions"], [dims(L=1, M=1, T=-2)])
        self.assertEqual(result["lhs_dimensions"], result["rhs_dimensions"])
        self.assertFalse(result["physical_validity_established"])
        self.assertFalse(result["dimensions_authenticated"])

    def test_dimension_mismatch(self):
        obj = equation()
        obj["rhs_terms"][0]["factors"][1]["dimensions"] = dims(L=1, T=-1)
        obj["status"] = "FAIL"
        self.assertEqual(validate_dimension_fixture(obj)["status"], "FAIL")

    def test_additive_terms_must_match(self):
        obj = equation()
        obj["rhs_terms"].append(term(factor("F2", dims(L=1, M=1, T=-2))))
        self.assertEqual(validate_dimension_fixture(obj)["status"], "PASS")
        obj["rhs_terms"].append(term(factor("length", dims(L=1))))
        obj["status"] = "FAIL"
        self.assertEqual(validate_dimension_fixture(obj)["status"], "FAIL")

    def test_division_and_powers(self):
        obj = equation()
        obj["lhs_terms"] = [term(factor("a", dims(L=1, T=-2)))]
        obj["rhs_terms"] = [term(factor("distance", dims(L=1)), factor("time", dims(T=1), -2))]
        self.assertEqual(validate_dimension_fixture(obj)["status"], "PASS")

    def test_dimensionless_ratio(self):
        obj = equation()
        obj["lhs_terms"] = [term()]
        obj["rhs_terms"] = [term(factor("x", dims(L=1)), factor("y", dims(L=1), -1))]
        self.assertEqual(validate_dimension_fixture(obj)["status"], "PASS")

    def test_inconsistent_declaration(self):
        obj = equation()
        obj["rhs_terms"][0]["factors"][0] = factor("F", dims(M=1))
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)

    def test_bad_exponents(self):
        for value in (True, 1.5, 17):
            obj = equation()
            obj["lhs_terms"][0]["factors"][0]["dimensions"]["L"] = value
            with self.subTest(value=value), self.assertRaises(ContractError):
                validate_dimension_fixture(obj)

    def test_bad_power_and_unknown_dimension(self):
        for power in (True, 9, 0.5):
            obj = equation()
            obj["lhs_terms"][0]["factors"][0]["power"] = power
            with self.assertRaises(ContractError):
                validate_dimension_fixture(obj)
        obj = equation()
        obj["lhs_terms"][0]["factors"][0]["dimensions"]["other"] = 0
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)

    def test_empty_equation_and_extra_expression_fields(self):
        obj = equation()
        obj["lhs_terms"] = []
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)
        obj = equation()
        obj["rhs_terms"][0]["expression"] = "m*a"
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)

    def test_false_pass_and_production_rejected(self):
        obj = equation()
        obj["rhs_terms"][0]["factors"][1]["dimensions"] = dims(T=1)
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)
        obj = equation()
        obj["record_scope"] = "PRODUCTION"
        with self.assertRaises(ContractError):
            validate_dimension_fixture(obj)
