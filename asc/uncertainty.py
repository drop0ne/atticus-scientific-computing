"""Bounded exact affine uncertainty checks for synthetic fixtures only.

No covariance is estimated or silently set to zero. This module validates
supplied arithmetic and matrix consistency, not the provenance, units,
measurement model, applicability or authenticity of the supplied evidence.
"""
from fractions import Fraction
from math import isqrt

from .contracts import fields, identifier, require
from .evidence import exact_fraction
from .registry import text_field
from .verification import common, fraction_text

MAX_INPUTS = 8

def _positive_semidefinite(matrix):
    """Exact symmetric Schur-complement elimination, including zero pivots.

    Caller supplies a symmetric square Fraction matrix of bounded size.
    A zero pivot requires the remaining part of that row to be zero;
    otherwise the matrix cannot be positive semidefinite.
    """
    work = [row[:] for row in matrix]
    n = len(work)
    for k in range(n):
        pivot = work[k][k]
        if pivot < 0:
            return False
        if pivot == 0:
            if any(work[k][j] != 0 for j in range(k + 1, n)):
                return False
            continue
        for i in range(k + 1, n):
            for j in range(i, n):
                value = work[i][j] - work[i][k] * work[k][j] / pivot
                work[i][j] = work[j][i] = value
    return True

def _standard_uncertainty(variance):
    """Represent an exact nonnegative square root without float rounding."""
    numerator = isqrt(variance.numerator)
    denominator = isqrt(variance.denominator)
    if numerator**2 == variance.numerator and denominator**2 == variance.denominator:
        return {"kind": "RATIONAL", "value": fraction_text(Fraction(numerator, denominator))}
    return {"kind": "SQRT_RATIONAL", "radicand": fraction_text(variance)}

def validate_affine_uncertainty_fixture(record):
    """Validate y=b+a^T x and variance a^T Sigma a over exact rational inputs.

    One declared common linear-scale unit; weights are dimensionless and
    offset is deterministic. At most eight distinct ordered quantities.
    Standard uncertainties and a full covariance matrix must be supplied
    explicitly, with a stated basis; missing covariance yields UNKNOWN.
    Exact-definition inputs have zero uncertainty. A supplied matrix must
    be symmetric, have diagonal u_i^2, and be positive semidefinite.
    PASS/FAIL concerns consistency of the claimed variance only, not the
    validity of a measurement model or a real scientific conclusion.
    """
    common(record, {"criterion", "unit", "offset", "inputs", "covariance",
                    "covariance_basis", "claimed_variance"},
           allowed_statuses=("PASS", "FAIL", "UNKNOWN"))
    require(record["criterion"] == "AFFINE_COVARIANCE_CONSISTENCY", "Unsupported uncertainty criterion")
    text_field(record["unit"], 128)
    text_field(record["covariance_basis"])
    offset = exact_fraction(record["offset"])
    inputs = record["inputs"]
    require(type(inputs) is list and 1 <= len(inputs) <= MAX_INPUTS, "Invalid input count")
    ids, values, weights, uncertainties = [], [], [], []
    for item in inputs:
        fields(item, {"id", "value", "coefficient", "uncertainty_kind", "standard_uncertainty"})
        identifier(item["id"], r"[A-Za-z][A-Za-z0-9_.-]{0,63}")
        require(item["id"] not in ids, "Duplicate quantity identity")
        ids.append(item["id"])
        values.append(exact_fraction(item["value"]))
        weights.append(exact_fraction(item["coefficient"]))
        kind = item["uncertainty_kind"]
        if kind == "UNKNOWN":
            require(item["standard_uncertainty"] is None, "Unknown uncertainty must be null")
            uncertainties.append(None)
        else:
            require(kind in ("DEFINITION_EXACT", "STANDARD_UNCERTAINTY"), "Unsupported uncertainty kind")
            u = exact_fraction(item["standard_uncertainty"])
            require(u >= 0, "Negative standard uncertainty")
            if kind == "DEFINITION_EXACT":
                require(u == 0, "Exact definition must have zero uncertainty")
            uncertainties.append(u)
    nominal = offset + sum((a*x for a, x in zip(weights, values)), Fraction(0))
    result = {"record_scope": "SYNTHETIC_FIXTURE", "input_order": ids,
              "nominal_value": fraction_text(nominal), "unit": record["unit"],
              "variance_unit": "(" + record["unit"] + ")^2",
              "model": "AFFINE", "covariance_authenticated": False,
              "measurement_model_validated": False, "independence_inferred": False}
    matrix = record["covariance"]
    if matrix is None:
        require(record["status"] == "UNKNOWN" and record["claimed_variance"] is None,
                "Missing covariance must remain UNKNOWN without a variance claim")
        return {**result, "status": "UNKNOWN", "reason": "COVARIANCE_NOT_SUPPLIED",
                "variance": None, "standard_uncertainty": None}
    require(all(u is not None for u in uncertainties), "Complete standard uncertainties required for supplied covariance")
    n = len(inputs)
    require(type(matrix) is list and len(matrix) == n, "Invalid covariance row count")
    rows = []
    for row in matrix:
        require(type(row) is list and len(row) == n, "Invalid covariance column count")
        rows.append([exact_fraction(v) for v in row])
    require(all(rows[i][j] == rows[j][i] for i in range(n) for j in range(n)),
            "Covariance must be symmetric")
    require(all(rows[i][i] == uncertainties[i]**2 for i in range(n)),
            "Covariance diagonal disagrees with standard uncertainty")
    require(_positive_semidefinite(rows), "Covariance must be positive semidefinite")
    variance = sum((weights[i]*rows[i][j]*weights[j] for i in range(n) for j in range(n)), Fraction(0))
    require(variance >= 0, "Internal variance invariant violated")
    claimed = exact_fraction(record["claimed_variance"])
    require(claimed >= 0, "Negative claimed variance")
    status = "PASS" if claimed == variance else "FAIL"
    require(record["status"] == status, "Declared uncertainty outcome disagrees with calculation")
    return {**result, "status": status, "variance": fraction_text(variance),
            "claimed_variance": fraction_text(claimed),
            "standard_uncertainty": _standard_uncertainty(variance)}
