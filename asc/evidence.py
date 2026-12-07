"""Validate the bounded scalar scientific-evidence contract; no truth certification."""
from copy import deepcopy
from fractions import Fraction
import re

from .contracts import fields, identifier, require, validate_exact, integer_text
from .registry import DIMENSIONS, text_field, text_list

STATUSES = {"PASS", "FAIL", "UNKNOWN", "NOT_APPLICABLE", "NOT_RUN"}
APPLICABILITY = {"APPLICABLE", "NOT_APPLICABLE", "UNKNOWN"}
SCALAR_CRITERION = "ABSOLUTE_DIFFERENCE_LE_TOLERANCE"

def exact_fraction(value):
    """Decode an already bounded typed exact scalar into an exact fraction."""
    validate_exact(value)
    if value["type"] == "integer":
        return Fraction(integer_text(value["value"]))
    return Fraction(integer_text(value["numerator"]), integer_text(value["denominator"], positive=True))

def immutable_reference(reference):
    """Validate reference identity fields, not the existence or truth of a source."""
    fields(reference, {"source_id", "edition", "sha256"})
    text_field(reference["source_id"])
    text_field(reference["edition"])
    identifier(reference["sha256"], r"[0-9a-f]{64}")

def validate_scalar_comparison(comparison):
    """Check recorded scalar arithmetic under a stated absolute tolerance.

    Values and tolerances are exact encodings, even when used to record
    approximate observations. The uncertainty is reported, not silently
    folded into the acceptance rule. Unit conversion is not implemented.
    """
    fields(comparison, {"criterion", "expected", "observed", "absolute_tolerance",
                        "uncertainty", "unit", "tolerance_rationale"})
    require(comparison["criterion"] == SCALAR_CRITERION, "Unsupported comparison criterion")
    text_field(comparison["unit"], 128)
    text_field(comparison["tolerance_rationale"])
    expected = exact_fraction(comparison["expected"])
    observed = exact_fraction(comparison["observed"])
    tolerance = exact_fraction(comparison["absolute_tolerance"])
    uncertainty = exact_fraction(comparison["uncertainty"])
    require(tolerance >= 0 and uncertainty >= 0, "Negative tolerance or uncertainty")
    return "PASS" if abs(observed - expected) <= tolerance else "FAIL"

def validate_check(record):
    """Validate one recorded check and its arithmetic consistency.

    Does not establish that a reference, observation, applicability claim,
    evidence digest, units, uncertainty or scientific model is authentic.
    Unknown, not-run and inapplicable checks cannot be promoted to PASS.
    """
    fields(record, {"schema_version", "check_id", "revision", "dimension", "status",
                    "applicability", "target", "regime", "assumptions", "reference",
                    "method", "backend", "precision", "comparison", "evidence",
                    "reason", "limitations"})
    require(record["schema_version"] == "0.1", "Unsupported evidence schema")
    identifier(record["check_id"], r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
    identifier(record["revision"], r"[1-9][0-9]{0,8}")
    dimension = record["dimension"]
    status = record["status"]
    applicability = record["applicability"]
    require(type(dimension) is str and dimension in DIMENSIONS, "Unknown scientific dimension")
    require(type(status) is str and status in STATUSES, "Unknown check status")
    require(type(applicability) is str and applicability in APPLICABILITY, "Unknown applicability")
    for key in ("target", "regime", "reason"):
        text_field(record[key])
    text_list(record["assumptions"])
    text_list(record["limitations"], allow_empty=True)
    if record["reference"] is not None:
        immutable_reference(record["reference"])
    for key in ("method", "backend", "precision"):
        if record[key] is not None:
            text_field(record[key])
    evidence = record["evidence"]
    require(type(evidence) is list and len(evidence) <= 32, "Invalid evidence list")
    for item in evidence:
        immutable_reference(item)
    if status in {"PASS", "FAIL"}:
        require(applicability == "APPLICABLE", "Conclusive check requires applicability")
        require(record["reference"] is not None and bool(evidence), "Conclusive check requires reference and evidence")
        require(all(record[key] is not None for key in ("method", "backend", "precision")), "Conclusive check requires method, backend and precision")
        require(validate_scalar_comparison(record["comparison"]) == status, "Recorded check disagrees with comparison")
    else:
        require(record["comparison"] is None, "Nonconclusive check cannot assert a completed scalar comparison")
        if status == "NOT_APPLICABLE":
            require(applicability == "NOT_APPLICABLE", "Inconsistent inapplicable check")
        else:
            require(applicability != "NOT_APPLICABLE", "Use NOT_APPLICABLE for inapplicable checks")
    return deepcopy(record)
