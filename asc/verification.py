"""Synthetic refinement and dimension-balance verification prototypes.

These functions operate only on bounded supplied records. They do not run a
solver, retrieve reference data, authenticate evidence, or prove convergence.
"""
from fractions import Fraction

from .contracts import fields, identifier, require
from .evidence import exact_fraction, immutable_reference
from .registry import text_field, text_list

BASE_DIMENSIONS = ("L", "M", "T", "I", "Theta", "N", "J")
MAX_LEVELS = 16
MAX_TERMS = 16
MAX_FACTORS = 16
COMMON_FIELDS = {"schema_version", "record_scope", "check_id", "revision",
                 "status", "target", "regime", "assumptions", "reference",
                 "evidence", "limitations", "method"}

def common(record, extra, *, allowed_statuses=("PASS", "FAIL")):
    """Require a completed, explicitly synthetic check record with evidence IDs."""
    fields(record, COMMON_FIELDS | set(extra))
    require(record["schema_version"] == "0.1", "Unsupported verification schema")
    require(record["record_scope"] == "SYNTHETIC_FIXTURE", "Only synthetic fixtures supported")
    identifier(record["check_id"], r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
    identifier(record["revision"], r"[1-9][0-9]{0,8}")
    require(record["status"] in allowed_statuses, "Unsupported synthetic check status")
    for key in ("target", "regime", "method"):
        text_field(record[key])
    text_list(record["assumptions"])
    text_list(record["limitations"])
    immutable_reference(record["reference"])
    evidence = record["evidence"]
    require(type(evidence) is list and 0 < len(evidence) <= 32, "Invalid evidence identities")
    for item in evidence:
        immutable_reference(item)

def fraction_text(value):
    """Render a derived exact fraction as text; no lossy binary float."""
    return f"{value.numerator}/{value.denominator}"

def validate_refinement_fixture(record):
    """Check finite error contraction against a declared independent reference.

    Require 3–16 levels with positive, strictly decreasing step sizes, an
    exact constant refinement ratio > 1, a contraction factor in (0,1),
    and a nonnegative final absolute-error tolerance. Compare supplied
    values using exact rational arithmetic. Reference independence and
    authenticity remain declarations. PASS is a finite sample result,
    never an asymptotic convergence proof or solver execution claim.
    """
    common(record, {"criterion", "unit", "step_unit", "precision", "reference_value",
                    "refinement_ratio", "maximum_error_ratio", "absolute_tolerance",
                    "tolerance_rationale", "levels"})
    require(record["criterion"] == "FINITE_REFERENCE_ERROR_CONTRACTION", "Unsupported refinement criterion")
    for key in ("unit", "step_unit", "precision", "tolerance_rationale"):
        text_field(record[key])
    reference = exact_fraction(record["reference_value"])
    ratio = exact_fraction(record["refinement_ratio"])
    q = exact_fraction(record["maximum_error_ratio"])
    tolerance = exact_fraction(record["absolute_tolerance"])
    require(ratio > 1 and 0 < q < 1 and tolerance >= 0, "Invalid refinement parameters")
    levels = record["levels"]
    require(type(levels) is list and 3 <= len(levels) <= MAX_LEVELS, "Invalid refinement level count")
    steps, errors = [], []
    for level in levels:
        fields(level, {"step", "observed"})
        h = exact_fraction(level["step"])
        require(h > 0, "Step must be positive")
        if steps:
            require(steps[-1] == ratio * h, "Step sequence disagrees with refinement ratio")
        steps.append(h)
        errors.append(abs(exact_fraction(level["observed"]) - reference))
    contraction = all(fine <= q * coarse for coarse, fine in zip(errors, errors[1:]))
    final_within_tolerance = errors[-1] <= tolerance
    status = "PASS" if contraction and final_within_tolerance else "FAIL"
    require(record["status"] == status, "Declared refinement outcome disagrees with evidence")
    return {
        "record_scope": "SYNTHETIC_FIXTURE", "status": status,
        "absolute_errors": [fraction_text(e) for e in errors],
        "contraction_pass": contraction,
        "final_tolerance_pass": final_within_tolerance,
        "asymptotic_convergence_proved": False,
        "reference_authenticated": False,
    }

def dimension_vector(value):
    """Validate a declared seven-component SI base-dimension exponent vector.

    Only integer exponents in [-16,16] are supported for input factors.
    This is a dimension signature, not a unit conversion or unit registry.
    """
    fields(value, BASE_DIMENSIONS)
    for key in BASE_DIMENSIONS:
        require(type(value[key]) is int and -16 <= value[key] <= 16,
                "Invalid base-dimension exponent")
    return tuple(value[key] for key in BASE_DIMENSIONS)

def term_dimension(term, declarations):
    """Combine declared factor dimensions for one multiplicative term.

    Each power is an integer in [-8,8]. An empty factor list denotes a
    dimensionless constant. Mathematical definedness is not checked.
    """
    fields(term, {"factors"})
    factors = term["factors"]
    require(type(factors) is list and len(factors) <= MAX_FACTORS, "Invalid factor count")
    result = [0] * len(BASE_DIMENSIONS)
    for factor in factors:
        fields(factor, {"quantity", "dimensions", "power"})
        identifier(factor["quantity"], r"[A-Za-z][A-Za-z0-9_]{0,63}")
        vector = dimension_vector(factor["dimensions"])
        name = factor["quantity"]
        if name in declarations:
            require(declarations[name] == vector, "Inconsistent declared quantity dimensions")
        else:
            declarations[name] = vector
        power = factor["power"]
        require(type(power) is int and -8 <= power <= 8, "Invalid dimension power")
        result = [a + power * b for a, b in zip(result, vector)]
    return tuple(result)

def validate_dimension_fixture(record):
    """Check dimensional homogeneity across all terms of a supplied equation.

    Input is a structured sum-of-products on each side, not executable
    expression text. Every term on both sides must share one dimension
    vector. The check does not establish physical correctness, validate
    declared dimensions, convert units, or handle affine/logarithmic units.
    """
    common(record, {"criterion", "lhs_terms", "rhs_terms"})
    require(record["criterion"] == "DECLARED_DIMENSION_HOMOGENEITY", "Unsupported dimension criterion")
    declarations = {}
    sides = []
    for key in ("lhs_terms", "rhs_terms"):
        terms = record[key]
        require(type(terms) is list and 1 <= len(terms) <= MAX_TERMS, "Invalid equation term count")
        sides.append([term_dimension(t, declarations) for t in terms])
    lhs, rhs = sides
    homogeneous = all(v == lhs[0] for v in lhs + rhs)
    status = "PASS" if homogeneous else "FAIL"
    require(record["status"] == status, "Declared dimensional outcome disagrees with evidence")
    return {
        "record_scope": "SYNTHETIC_FIXTURE", "status": status,
        "lhs_dimensions": [dict(zip(BASE_DIMENSIONS, v)) for v in lhs],
        "rhs_dimensions": [dict(zip(BASE_DIMENSIONS, v)) for v in rhs],
        "physical_validity_established": False,
        "dimensions_authenticated": False,
    }
