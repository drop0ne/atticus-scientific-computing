"""Independent mathematical checks for the R42 synthetic sidecar.

Only the standard library is used. The reference shares CPython binary64
conversion, Fraction arithmetic and the probability model with the candidate.
No producer code, factorization, descriptor builder or sample output supplies
an expected transition. External authority and hash checks belong to the caller.
"""
from fractions import Fraction
import math
import re
import struct


def _real(word):
    if type(word) is not str or not re.fullmatch("[0-9a-f]{16}", word):
        raise ValueError("BINARY64_WORD")
    value, = struct.unpack(">d", bytes.fromhex(word))
    if not math.isfinite(value):
        raise ValueError("NONFINITE_WORD")
    return value


def _rounded(rational, field):
    try:
        result = float(rational)
    except OverflowError as exc:
        raise ValueError(field + "_OVERFLOW") from exc
    if not math.isfinite(result):
        raise ValueError(field + "_OVERFLOW")
    if not result and rational:
        raise ValueError(field + "_UNDERFLOW")
    return result


def _positive(matrix, field):
    """Check the stored matrix by exact symmetric elimination, at most 3 pivots."""
    a = [list(map(Fraction, row)) for row in matrix]
    if any(a[i][j] != a[j][i] for i in range(len(a)) for j in range(i)):
        raise ValueError(field + "_SYMMETRY")
    for k, row in enumerate(a):
        if row[k] <= 0:
            raise ValueError(field + "_PD")
        for other in a[k+1:]:
            multiple = other[k] / row[k]
            for j in range(k+1, len(a)):
                other[j] -= multiple * row[j]


def _covariance(scatter, df):
    if df is not None and df <= 2:
        return None
    # v1 rounds the multiplier and then the product of two *stored*
    # binary64 values. A positive multiplier preserves either zero sign.
    factor = Fraction(1) if df is None else Fraction(float(Fraction(df, df-2)))
    result = [[x if x == 0 else _rounded(Fraction(x) * factor, "COVARIANCE")
               for x in row] for row in scatter]
    _positive(result, "COVARIANCE")
    return result


def _expand(law, n, conditioning):
    names = law["coordinates"]
    if type(names) is not list or len(names) != n:
        raise ValueError("COORDINATE_DIMENSION")
    if any(type(x) is not str or not x.isascii() or not x.isidentifier()
           or len(x) > 32 for x in names):
        raise ValueError("COORDINATE_IDENTIFIER")
    if len(set(names)) != n:
        raise ValueError("COORDINATE_UNIQUENESS")
    if law["units"] != "1":
        raise ValueError("UNITS")
    df = law["df"]
    if not (law["family"] == "GAUSSIAN" and df is None or
            law["family"] == "STUDENT_T" and type(df) is int and 1 <= df <= 1000):
        raise ValueError("FAMILY_DF")
    if type(law["location"]) is not list or len(law["location"]) != n:
        raise ValueError("LOCATION_DIMENSION")
    rows = law["scatter"]
    if type(rows) is not list or len(rows) != n or any(
            type(row) is not list or len(row) != n for row in rows):
        raise ValueError("SCATTER_DIMENSION")
    matrix = [list(map(_real, row)) for row in rows]
    _positive(matrix, "SCATTER")
    return {
        "schema": "ASC-ELLIPTICAL-LAW-1",
        "family": law["family"], "df": df, "units": "1",
        "coordinates": names.copy(), "location": list(map(_real, law["location"])),
        "scatter": matrix, "covariance": _covariance(matrix, df),
        "marginals": ["IDENTITY"] * n,
        "scatter_convention": "ELLIPTICAL_SCALE_MATRIX",
        "covariance_convention": "GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
        "conditioning": conditioning,
    }


def _step(parent, step):
    names, df = parent["coordinates"], parent["df"]
    if len(names) < 2:
        raise ValueError("PARENT_DIMENSION")
    if type(step["coordinate"]) is not str or type(step["value"]) is not str:
        raise ValueError("SINGLE_OBSERVATION")
    name = step["coordinate"]
    if name not in names:
        raise ValueError("COORDINATE_MEMBERSHIP")
    if df == 1000:
        raise ValueError("DF_INPUT_LIMIT")
    value = _real(step["value"])
    j = names.index(name)
    retained = [i for i in range(len(names)) if i != j]
    m = list(map(Fraction, parent["location"]))
    a = [list(map(Fraction, row)) for row in parent["scatter"]]
    pivot = a[j][j]
    d = Fraction(value) - m[j]
    # Bordered minors, evaluated without rounding the unscaled Schur
    # complement into the Student scatter calculation.
    expected_m = [_rounded((pivot*m[i] + a[i][j]*d) / pivot, "LOCATION")
                  for i in retained]
    minors = [[pivot*a[i][k] - a[i][j]*a[j][k] for k in retained] for i in retained]
    child_df = None if df is None else df + 1
    multiplier = (1 / pivot if df is None else
                  (df*pivot + d*d) / (child_df*pivot*pivot))
    expected_s = [[_rounded(x * multiplier, "SCATTER") for x in row] for row in minors]
    _positive(expected_s, "SCATTER")
    schur = [[_rounded(x / pivot, "SCHUR") for x in row] for row in minors]
    _positive(schur, "SCHUR")
    _covariance(expected_s, child_df)

    context = {"coordinate": name, "value": value, "parent_df": df}
    actual = _expand(step["law"], len(retained), context)
    if actual["coordinates"] != [names[i] for i in retained]:
        raise ValueError("TRANSITION_COORDINATES")
    if actual["df"] != child_df:
        raise ValueError("TRANSITION_DF")
    # Float equality alone would conflate the signs of zero.
    if any(x.hex() != y.hex() for x, y in zip(actual["location"], expected_m, strict=True)):
        raise ValueError("TRANSITION_LOCATION")
    for row, target in zip(actual["scatter"], expected_s, strict=True):
        if any(x.hex() != y.hex() for x, y in zip(row, target, strict=True)):
            raise ValueError("TRANSITION_SCATTER")
    return actual


def verify_laws(sidecar: dict) -> list[dict]:
    """Expand a decoded root and one or two verified scalar updates in order.

    Snapshots are dimensionless. Each update uses the preceding stored words,
    including their rounding, and resolves its own immediate coordinate index.
    Raise ValueError on mathematical refusal before returning any descriptors.
    """
    steps = sidecar["steps"]
    if type(steps) is not list or not steps:
        raise ValueError("OBSERVATION_COUNT")
    laws = [_expand(sidecar["root"]["law"], 3, None)]
    for step in steps:
        laws.append(_step(laws[-1], step))
    return laws
