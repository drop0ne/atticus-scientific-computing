"""Analytic probes for the fixed R41-A03 factor and conditioning domains.

Factor probes call the active sampling verifier. Conditioning probes call the
public checkout APIs and compare with analytic targets or registered R40 data.
None of the conditioning values is used to derive a reference factor.
"""
from fractions import Fraction
from itertools import permutations, product
import json
import math
from pathlib import Path
import struct
import sys


FIXTURE = Path(__file__).resolve().parents[1] / "trials/elliptical_conditioning_v1.json"
CONDITION_REL = Fraction(5, 10**13)
FACTOR_REL = Fraction(2, 10**15)


def _r40_fixture():
    return json.loads(FIXTURE.read_bytes())


def _rank(value):
    magnitude = struct.unpack(">Q", struct.pack(">d", abs(value)))[0]
    return -magnitude if value < 0 else magnitude


def _json_value(value):
    """Preserve a failing nonfinite observation without writing a JSON NaN."""
    if type(value) is float and not math.isfinite(value):
        return repr(value)
    if isinstance(value, dict):
        return {k: _json_value(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(v) for v in value]
    return value


def _mismatches(observed, expected, relative, max_ulps, path="result"):
    if type(observed) is not type(expected):
        yield path + ": type"
    elif isinstance(expected, dict):
        if observed.keys() != expected.keys():
            yield path + ": fields"
        for key in expected:
            if key in observed:
                yield from _mismatches(observed[key], expected[key], relative, max_ulps, path + "." + key)
    elif isinstance(expected, list):
        if len(observed) != len(expected):
            yield path + ": length"
        for i, (x, y) in enumerate(zip(observed, expected)):
            yield from _mismatches(x, y, relative, max_ulps, f"{path}[{i}]")
    elif type(expected) is float:
        if not math.isfinite(observed):
            yield path + ": nonfinite"
        elif abs(expected) < sys.float_info.min:
            if observed != expected:
                yield path + ": zero or subnormal"
        else:
            error = abs(Fraction(observed) - Fraction(expected))
            if error > abs(Fraction(expected)) * relative:
                yield path + ": relative error"
            if max_ulps is not None and abs(_rank(observed) - _rank(expected)) > max_ulps:
                yield path + ": ULP distance"
    elif observed != expected:
        yield path + ": value"


def _probe(inputs, expected, operation, relative=CONDITION_REL, max_ulps=8):
    """Keep each observation, its target, and any discrepancy at its field path."""
    record = {"inputs": inputs, "expected": expected}
    try:
        observed = operation()
        record["observed"] = _json_value(observed)
        problems = list(_mismatches(observed, expected, relative, max_ulps))
    except Exception as exc:
        record["exception"] = {"type": type(exc).__name__, "message": str(exc)}
        problems = ["operation or comparison raised"]
    record["status"] = "FAIL" if problems else "PASS"
    record["problems"] = problems
    return record


def _reconstruct(matrix):
    from tools.verify_elliptical_conditioning import _reference_lower

    lower = _reference_lower([row.copy() for row in matrix])
    n = len(matrix)
    if type(lower) is not list or len(lower) != n or any(
            type(row) is not list or len(row) != n for row in lower):
        raise ValueError("returned factor is not square with the input dimension")
    return {
        "lower_triangular": all(lower[i][j] == 0 for i in range(n) for j in range(i + 1, n)),
        "positive_diagonal": all(lower[i][i] > 0 for i in range(n)),
        "finite": all(math.isfinite(x) for row in lower for x in row),
        "reconstruction": [[math.fsum(x * y for x, y in zip(left, right, strict=True))
                            for right in lower] for left in lower],
    }


def _factor_probes():
    fixture = _r40_fixture()
    matrices = {name: fixture["cases"][name]["scatter"] for name in fixture["families_order"]}
    matrices["diagonal"] = [[4.0, 0.0], [0.0, 1.0]]
    for name, scatter in matrices.items():
        for order in permutations(range(len(scatter))):
            for signs in product((-1, 1), repeat=len(scatter)):
                matrix = [[signs[i] * signs[j] * scatter[a][b] for j, b in enumerate(order)]
                          for i, a in enumerate(order)]
                expected = {"lower_triangular": True, "positive_diagonal": True, "finite": True,
                            "reconstruction": matrix}
                inputs = {"law": name, "order": list(order), "signs": list(signs)}
                yield _probe(inputs, expected, lambda: _reconstruct(matrix), FACTOR_REL, None)


def _two_axis_condition(rho, df, delta):
    from asc.elliptical import condition

    matrix = [[4.0, 2.0 * rho], [2.0 * rho, 1.0]]
    return condition([1.5, -0.5], matrix, df, 1, -0.5 + delta)


def _two_axis_expected(rho, df, delta):
    # One retained coordinate. Parent marginal variances are 4 and 1.
    variance = 4 - 4 * Fraction(rho)**2
    child = None if df is None else df + 1
    factor = 1 if child is None else (df + Fraction(delta)**2) / child
    scatter = float(variance * factor)
    covariance = None if child is not None and child <= 2 else [[
        scatter if child is None else scatter * float(Fraction(child, child - 2))]]
    return {"remaining": [0], "location": [float(Fraction(3, 2) + 2 * Fraction(rho) * Fraction(delta))],
            "schur": [[float(variance)]], "scatter": [[scatter]], "df": child, "covariance": covariance}


def _schur_signs(rho):
    actual = _two_axis_condition(rho, None, 2)
    s = actual["schur"][0][0]
    return {"conditional": actual, "variance_in_bounds": 0 < s <= 4, "reconstructed_variance": s + (2 * rho)**2}


def _sign_probes():
    for rho in (-0.5, 0.0, 0.5):
        expected = {"conditional": _two_axis_expected(rho, None, 2), "variance_in_bounds": True,
                    "reconstructed_variance": 4.0}
        yield _probe({"rho": rho, "delta": 2, "observed_index": 1}, expected, lambda: _schur_signs(rho))


def _public_condition(names, matrix, df, obs, value):
    from asc.elliptical import condition, condition_law, make_law

    indexed = condition([0.0] * len(names), [row.copy() for row in matrix], df, obs, value)
    law = make_law(names.copy(), [0.0] * len(names), [row.copy() for row in matrix], df)
    named = condition_law(law, names[obs], value)
    return {"indexed": indexed, "named": {k: named[k] for k in (
        "coordinates", "conditioning", "location", "scatter", "covariance", "df")}}


def _congruence_probes():
    fixture = _r40_fixture()
    base = fixture["base"]
    scales = [2.0**-24, -4.0, 2.0**18]
    for order in permutations(range(3)):
        named_axes = [base["indices"][i] for i in order]
        obs = order.index(1)
        keep = [i for i in range(3) if i != obs]
        retained = [order[i] for i in keep]
        matrix = [[scales[a] * scales[b] * base["scatter"][a][b] for b in order] for a in order]
        observation = scales[1] * base["observed_value"]
        for case, df in (("g_cond", None), ("t_cond", 6)):
            ref = fixture["cases"][case]
            # The R40 retained order is original axes 0 and 2.
            positions = [{0: 0, 2: 1}[a] for a in retained]

            def congruence(target):
                return [[scales[a] * scales[b] * target[i][j]
                         for b, j in zip(retained, positions, strict=True)]
                        for a, i in zip(retained, positions, strict=True)]

            common = {"location": [scales[a] * ref["location"][i]
                                   for a, i in zip(retained, positions, strict=True)],
                      "scatter": congruence(ref["scatter"]), "covariance": congruence(ref["covariance"]),
                      "df": ref["df"]}
            schur = congruence(fixture["cases"]["g_cond"]["scatter"])
            expected = {"indexed": {"remaining": keep, "schur": schur, **common},
                        "named": {"coordinates": [named_axes[i] for i in keep],
                                  "conditioning": {"coordinate": named_axes[obs], "value": observation,
                                                   "parent_df": df}, **common}}
            inputs = {"law": case, "order": list(order), "scales": scales,
                      "observed_index": obs, "observed_value": observation}
            yield _probe(inputs, expected, lambda: _public_condition(named_axes, matrix, df, obs, observation))


def _student_probes():
    for delta in (-2.0, 0.0, 2.0):
        for df in (None, 1, 2, 6):
            expected = _two_axis_expected(0.5, df, delta)
            yield _probe({"df": df, "delta": delta, "rho": 0.5, "observed_index": 1}, expected,
                         lambda: _two_axis_condition(0.5, df, delta))


def _rounded_child_observation(api, matrix, diagnostics):
    from asc.elliptical import condition, condition_law, make_law

    # df=2 parent covariance is undefined. Conditioning independent Z at one gives
    # a df=3 child with Schur scatter unchanged; its v1 covariance multiplier is 3.
    a, b, c = matrix[0][0], matrix[0][1], matrix[1][1]
    exact_det = Fraction(a) * Fraction(c) - Fraction(b)**2
    rounded_det = Fraction(3 * a) * Fraction(3 * c) - Fraction(3 * b)**2
    result = {"scatter_determinant": str(exact_det), "rounded_covariance_determinant": str(rounded_det)}
    location = [0.0, 0.0, 0.0]
    if api == "named":
        law = make_law(["X", "Y", "Z"], location, matrix, 2)
    try:
        value = condition(location, matrix, 2, 2, 1.0) if api == "indexed" else condition_law(law, "Z", 1.0)
    except ValueError as exc:
        diagnostics["concrete_exception"] = type(exc).__name__
        return {**result, "disposition": "REFUSE", "exception_family": "ValueError", "diagnostic": str(exc)}
    return {**result, "disposition": "ACCEPT", "descriptor": value}


def _rounded_covariance_probes():
    words = ["0x1.fffffffffffecp-1", "0x1.fffffffffffedp-1", "0x1.fffffffffffefp-1"]
    a, b, c = map(float.fromhex, words)
    expected = {"scatter_determinant": "9007199254740971/81129638414606681695789005144064",
                "rounded_covariance_determinant": "-1/5070602400912917605986812821504",
                "disposition": "REFUSE", "exception_family": "ValueError",
                "diagnostic": "Law covariance loses positive definiteness in binary64"}
    for api in ("indexed", "named"):
        matrix = [[a, b, 0.0], [b, c, 0.0], [0.0, 0.0, 1.0]]
        diagnostics = {}
        record = _probe({"api": api, "retained_scatter_hex": words, "parent_df": 2, "observed_index": 2,
                         "observed_value": 1.0}, expected,
                        lambda: _rounded_child_observation(api, matrix, diagnostics))
        yield {**record, **diagnostics}


def run_cases():
    """Return all invariant verdicts, including every measured subcase."""
    checks = (("INV-A03-01", _factor_probes, 120), ("INV-A03-02", _sign_probes, 3),
              ("INV-A03-03", _congruence_probes, 12), ("INV-A03-04", _student_probes, 12),
              ("INV-A03-05", _rounded_covariance_probes, 2))
    receipt = {}
    for name, generate, expected_count in checks:
        probes = []
        problems = []
        try:
            for probe in generate():
                probes.append(probe)
        except Exception as exc:
            problems.append({"type": type(exc).__name__, "message": str(exc)})
        passed = sum(probe["status"] == "PASS" for probe in probes)
        receipt[name] = {"status": "PASS" if passed == len(probes) == expected_count and not problems else "FAIL",
                         "expected_probes": expected_count, "observed_probes": len(probes),
                         "passed_probes": passed, "problems": problems, "probes": probes}
    return receipt
