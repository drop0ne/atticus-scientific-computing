"""Independent exact minor-ratio reference and field-level checks for fixed R41-A cases.

This module uses only Python's standard library. It does not call the implementation,
a Cholesky routine, a production validator or a sampling routine.
"""
from fractions import Fraction
from itertools import permutations
import json
import math
from pathlib import Path
import sys


FIXTURE = "trials/conditioning_r41a_v1.json"
ROOT = Path(__file__).resolve().parents[1]


class OutsideDomain(ValueError):
    """Expected mathematical or representation refusal for a registered input."""


def rational(value):
    if type(value) not in (float, int):
        raise OutsideDomain("input_type")
    try:
        binary = float(value)
    except OverflowError as exc:
        raise OutsideDomain("input_range") from exc
    if not math.isfinite(binary) or binary != value:
        raise OutsideDomain("input_range")
    return Fraction.from_float(binary)


def rounded(value):
    try:
        output = float(value)
    except OverflowError as exc:
        raise OutsideDomain("output_overflow") from exc
    if not math.isfinite(output):
        raise OutsideDomain("output_overflow")
    if value and output == 0:
        raise OutsideDomain("output_underflow")
    return output


def determinant(matrix):
    """Leibniz expansion for at most three rows, with exact signed products."""
    result = Fraction(0)
    for order in permutations(range(len(matrix))):
        inversions = sum(i > j for a, i in enumerate(order) for j in order[a+1:])
        product = math.prod(matrix[row][col] for row, col in enumerate(order))
        result += (-1 if inversions % 2 else 1) * product
    return result


def positive_definite(matrix):
    # Sylvester's criterion, applied only to symmetric matrices.
    return all(determinant([row[:k] for row in matrix[:k]]) > 0
               for k in range(1, len(matrix) + 1))


def matrix_round(matrix):
    result = [[rounded(x) for x in row] for row in matrix]
    if not positive_definite([[Fraction(x) for x in row] for row in result]):
        raise OutsideDomain("rounded_matrix_lost_pd")
    return result


def descriptor_covariance(scatter, df):
    """Preserve v1 covariance derived from stored binary64 scatter and multiplier."""
    if df is not None and df <= 2:
        return None
    multiplier = Fraction(1) if df is None else Fraction(float(Fraction(df, df - 2)))
    return [[rounded(Fraction(x) * multiplier) for x in row] for row in scatter]


def input_numbers(value):
    """Decode nonfinite test inputs while keeping every expected result strict JSON."""
    if isinstance(value, list):
        return [input_numbers(x) for x in value]
    if type(value) is str:
        return {"$nan": math.nan, "$+inf": math.inf, "$-inf": -math.inf}.get(value, value)
    return value


def reference(case):
    """Return the exact-reference output rounded to the registered public representation."""
    location = input_numbers(case["location"])
    scatter = input_numbers(case["scatter"])
    obs = case["observed_index"]
    df = case["df"]
    if len(location) not in (2, 3) or len(scatter) != len(location):
        raise OutsideDomain("dimension")
    if type(obs) is not int or not 0 <= obs < len(location):
        raise OutsideDomain("single_observed_coordinate")
    if df is not None and (type(df) is not int or not 1 <= df <= 999):
        raise OutsideDomain("df")
    if not all(type(row) is list and len(row) == len(location) for row in scatter):
        raise OutsideDomain("dimension")
    m = [rational(x) for x in location]
    a = [[rational(x) for x in row] for row in scatter]
    y = rational(input_numbers(case["observed_value"]))
    if any(a[i][j] != a[j][i] for i in range(len(a)) for j in range(i)):
        raise OutsideDomain("asymmetric")
    if not positive_definite(a):
        raise OutsideDomain("parent_not_pd")
    descriptor_covariance(scatter, df)
    # Border minors divided by the marginal determinant give each Schur entry.
    keep = [i for i in range(len(a)) if i != obs]
    marginal = determinant([[a[obs][obs]]])
    schur = [[determinant([[a[obs][obs], a[obs][j]], [a[i][obs], a[i][j]]])
              / marginal for j in keep] for i in keep]
    innovation = y - m[obs]
    means = [rounded((m[i] * marginal + a[i][obs] * innovation) / marginal) for i in keep]
    # Combine the quadratic form and degrees of freedom before dividing.
    scale = Fraction(1) if df is None else (
        (df * marginal + innovation * innovation) / ((df + 1) * marginal))
    scatter_out = matrix_round([[scale * x for x in row] for row in schur])
    df_out = None if df is None else df + 1
    return {"remaining": keep, "location": means, "schur": matrix_round(schur),
            "scatter": scatter_out, "df": df_out,
            "covariance": descriptor_covariance(scatter_out, df_out)}


def expected(case):
    try:
        return {"status": "ACCEPT", "result": reference(case)}
    except OutsideDomain as exc:
        return {"status": "REFUSE", "reference_reason": str(exc)}


def require(check, message):
    if not check:
        raise ValueError(message)


def check_numbers(actual, expected_value, path):
    if type(expected_value) is list:
        require(type(actual) is list and len(actual) == len(expected_value), path + ": shape")
        for i, ref in enumerate(expected_value):
            check_numbers(actual[i], ref, f"{path}[{i}]")
    elif expected_value is None:
        require(actual is None, path + ": undefined value")
    elif type(expected_value) is int:
        require(type(actual) is int and actual == expected_value, path + ": integer")
    else:
        require(type(actual) is float and math.isfinite(actual), path + ": finite binary64")
        if abs(expected_value) < sys.float_info.min:
            require(actual == expected_value, path + ": zero/subnormal error")
        else:
            error = abs(Fraction(actual) - Fraction(expected_value))
            limit = min(abs(Fraction(expected_value)) * Fraction(5, 10**13),
                        8 * Fraction(math.ulp(expected_value)))
            require(error <= limit, path + ": accuracy")


def check_output(case, observed):
    """Check each public interface and every conditional numeric field individually."""
    ref = case["expected"]
    require(set(observed) == {"indexed", "named"}, case["id"] + ": public interfaces")
    for kind, outcome in observed.items():
        where = case["id"] + "." + kind
        require(outcome.get("status") == ref["status"], where + ": disposition")
        if ref["status"] == "REFUSE":
            require(set(outcome) == {"status", "exception", "message"} and
                    outcome["exception"] in ("ValueError", "ContractError") and
                    type(outcome["message"]) is str and bool(outcome["message"]), where + ": explicit refusal")
            continue
        require(set(outcome) == {"status", "result"} and type(outcome["result"]) is dict,
                where + ": accepted result")
        actual = outcome["result"]
        target = ref["result"]
        if kind == "indexed":
            require(actual.keys() == target.keys(), where + ": result fields")
            fields = tuple(target)
        else:
            keep_names = [case["coordinates"][i] for i in target["remaining"]]
            require(actual.get("coordinates") == keep_names and actual.get("schema") == "ASC-ELLIPTICAL-LAW-1",
                    where + ": retained axis names or law schema")
            require(actual.get("family") == ("GAUSSIAN" if target["df"] is None else "STUDENT_T")
                    and actual.get("units") == "1" and actual.get("marginals") == ["IDENTITY"] * len(keep_names),
                    where + ": law semantics")
            recorded = actual.get("conditioning")
            require(isinstance(recorded, dict) and recorded.get("coordinate") ==
                    case["coordinates"][case["observed_index"]], where + ": observed axis")
            check_numbers(recorded.get("value"), float(case["observed_value"]), where + ".observation")
            require("parent_df" in recorded, where + ": missing parent df")
            check_numbers(recorded["parent_df"], case["df"], where + ".parent_df")
            fields = ("location", "df", "scatter", "covariance")
        for field in fields:
            require(field in actual, where + ": missing " + field)
            check_numbers(actual[field], target[field], where + "." + field)


def load_cases():
    fixture = json.loads((ROOT / FIXTURE).read_bytes())
    require(fixture["schema"] == "ASC-R41A-CONDITIONING-FIXTURES-1", "unknown fixture")
    cases = fixture["cases"]
    require(len({c["id"] for c in cases}) == len(cases), "duplicate case")
    for case in cases:
        require(case["expected"] == expected(case), "frozen reference differs: " + case["id"])
    return cases
