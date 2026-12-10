"""Run the local R41-A02 numerical gate. Use python -m tools.run_conditioning_r41a OUTPUT."""
import argparse
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

from asc import elliptical
from tools import conditioning_r41a_reference as oracle
from tools.conditioning_r41a_registration import check_case, float_rank


ROOT = Path(__file__).resolve().parents[1]
NUMERIC_FIELDS = ("location", "schur", "scatter", "covariance")
SOURCES = ("asc/__init__.py", "asc/contracts.py", "asc/elliptical.py",
           "asc/numerical_arrays.py", oracle.FIXTURE, "tools/conditioning_r41a_reference.py",
           "tools/conditioning_r41a_registration.py", "tools/run_conditioning_r41a.py")


def sha256_json(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def source_identity():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    head = git("rev-parse", "HEAD")
    files = {}
    for path in SOURCES:
        data = (ROOT / path).read_bytes()
        blob = git("rev-parse", f"{head}:{path}")
        if blob != git("hash-object", "--no-filters", path):
            raise ValueError(f"Working source differs from candidate {head}: {path}")
        files[path] = {"git_blob": blob, "sha256": hashlib.sha256(data).hexdigest()}
    return {"revision": head, "tree": git("rev-parse", f"{head}^{{tree}}"), "files": files}


def capture(operation, *args):
    try:
        result = operation(*args)
    except ValueError as exc:
        return {"status": "REFUSE", "exception": type(exc).__name__, "message": str(exc)}
    except Exception as exc:
        return {"status": "ERROR", "exception": type(exc).__name__, "message": str(exc),
                "traceback": traceback.format_exc()}
    return {"status": "ACCEPT", "result": result}


def observed_coordinate(index, names):
    if type(index) is int and 0 <= index < len(names):
        return names[index]
    if type(index) is list:
        return [observed_coordinate(i, names) for i in index]
    return index


def raw_parent(names, location, scatter, df):
    """Pass original fields to named ingress when the public factory rejects the parent."""
    cov = None
    if df is None:
        cov = deepcopy(scatter)
    elif df > 2:
        cov = [[x * (df / (df - 2)) for x in row] for row in scatter]
    return {"schema": "ASC-ELLIPTICAL-LAW-1", "coordinates": names, "location": location,
            "scatter": scatter, "df": df, "conditioning": None, "units": "1",
            "family": "GAUSSIAN" if df is None else "STUDENT_T", "marginals": ["IDENTITY"] * len(names),
            "scatter_convention": "ELLIPTICAL_SCALE_MATRIX",
            "covariance_convention": "GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
            "covariance": cov}


def observe(case):
    names = case["coordinates"]
    loc, scatter, index, value, df = [oracle.input_numbers(case[key])
                                      for key in ("location", "scatter", "observed_index", "observed_value", "df")]
    indexed = capture(elliptical.condition, deepcopy(loc), deepcopy(scatter), df, index, value)
    parent = capture(elliptical.make_law, names.copy(), deepcopy(loc), deepcopy(scatter), df)
    if parent["status"] == "ACCEPT":
        descriptor = parent["result"]
    else:
        descriptor = raw_parent(names.copy(), loc, scatter, df)
    named = capture(elliptical.condition_law, descriptor, observed_coordinate(index, names), value)
    return {"indexed": indexed, "named": named}, parent


def numeric_errors(actual, target, path):
    if type(target) is list and type(actual) is list:
        for i, (item, ref) in enumerate(zip(actual, target)):
            yield from numeric_errors(item, ref, f"{path}[{i}]")
    elif type(target) is float and type(actual) is float and math.isfinite(actual):
        relative = None
        if target:
            relative = abs(Fraction(actual) - Fraction(target)) / abs(Fraction(target))
        elif actual == 0:
            relative = Fraction(0)
        yield path, relative, abs(float_rank(actual) - float_rank(target))


def output_errors(case, observed):
    if case["expected"]["status"] != "ACCEPT":
        return
    ref = case["expected"]["result"]
    for api, outcome in observed.items():
        if outcome["status"] != "ACCEPT" or not isinstance(outcome["result"], dict):
            continue
        result = outcome["result"]
        for field in NUMERIC_FIELDS:
            if api == "named" and field == "schur":
                continue
            yield from numeric_errors(result.get(field), ref[field], f"{api}.{field}")
        if api == "named" and isinstance(result.get("conditioning"), dict):
            value = result["conditioning"].get("value")
            yield from numeric_errors(value, float(case["observed_value"]), "named.conditioning.value")


def finite_ratio(value):
    """Keep an exact printable ratio if binary64 cannot represent the error magnitude."""
    if value is None:
        return None
    try:
        return float(value)
    except OverflowError:
        return str(value)


def mutation_checks(case, observed):
    checks = {}
    for api in ("indexed", "named"):
        altered = deepcopy(observed)
        if altered[api]["status"] != "ACCEPT":
            checks[api] = {"status": "FAIL", "reason": "candidate did not return the mandatory result"}
            continue
        for field in (("schur", "scatter", "covariance") if api == "indexed" else ("scatter", "covariance")):
            altered[api]["result"][field] = [[1.0e-200]]
        try:
            check_case(case, altered)
        except ValueError as exc:
            checks[api] = {"status": "REJECTED", "exception": type(exc).__name__, "message": str(exc)}
        else:
            checks[api] = {"status": "FAIL", "reason": "registered scorer accepted the historical result"}
    return checks


def run_gate(cases):
    rows = []
    mutation = {}
    worst_relative, worst_ulp = None, None
    measured_count = 0
    for case in cases:
        observed, parent = observe(case)
        verdict = capture(check_case, case, observed)
        problems = []
        if verdict["status"] != "ACCEPT":
            problems.append({"stage": "registered_scorer", "diagnostic": verdict})
        if parent["status"] == "ERROR" or (
                case["expected"]["status"] == "ACCEPT" and parent["status"] != "ACCEPT"):
            problems.append({"stage": "parent_factory", "diagnostic": parent})
        errors = {}
        for path, relative, ulps in output_errors(case, observed):
            measured_count += 1
            errors[path] = {"relative_error": finite_ratio(relative), "ulp_distance": ulps}
            if relative is not None and (worst_relative is None or relative > worst_relative[0]):
                worst_relative = (relative, case["id"], path)
            if worst_ulp is None or ulps > worst_ulp[0]:
                worst_ulp = (ulps, case["id"], path)
        inputs = {k: case[k] for k in ("coordinates", "location", "scatter", "df", "observed_index", "observed_value")}
        rows.append({"id": case["id"], "input_sha256": sha256_json(inputs),
                     "expected": case["expected"], "observed": observed,
                     "parent_factory": parent if parent["status"] != "ACCEPT" else {"status": "ACCEPT"},
                     "errors": errors, "status": "FAIL" if problems else "PASS", "problems": problems})
        if case["id"] == "mandatory_tiny" and not problems:
            mutation = mutation_checks(case, observed)
    passed = sum(row["status"] == "PASS" for row in rows)
    mutations_pass = len(mutation) == 2 and all(x["status"] == "REJECTED" for x in mutation.values())
    return {"status": "PASS" if passed == 45 and len(rows) == 45 and mutations_pass else "FAIL",
            "case_passed": passed, "case_total": len(rows),
            "expected_accept": sum(row["expected"]["status"] == "ACCEPT" for row in rows),
            "expected_refuse": sum(row["expected"]["status"] == "REFUSE" for row in rows),
            "api_calls": 2 * len(rows), "measured_float_fields": measured_count,
            "maximum_relative_error": ({"value": finite_ratio(worst_relative[0]), "case": worst_relative[1],
                                        "field": worst_relative[2]} if worst_relative is not None else None),
            "maximum_ulp_distance": ({"value": worst_ulp[0], "case": worst_ulp[1],
                                      "field": worst_ulp[2]} if worst_ulp is not None else None),
            "mutation": {"case": "mandatory_tiny", "historical_wrong_value": 1.0e-200,
                         "correct_reference": 7.5e-201, "result": mutation}, "cases": rows}


def json_safe(value):
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [json_safe(v) for v in value]
    if type(value) is float and not math.isfinite(value):
        return {"nonfinite_binary64": repr(value)}
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new local receipt path")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("receipt already exists; supply a new path for this attempt")
    started = time.perf_counter_ns()
    started_cpu = time.process_time_ns()
    source = source_identity()
    receipt = run_gate(oracle.load_cases())
    for row in receipt["cases"]:
        row["execution_revision"] = source["revision"]
    receipt.update(schema="ASC-CONDITIONING-R41A02-LOCAL-GATE-1", packet="ASC-WP-20261209-R41-A02",
                   source=source, python=platform.python_version(), platform=platform.system(),
                   wall_ns=time.perf_counter_ns() - started, cpu_ns=time.process_time_ns() - started_cpu)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(json_safe(receipt), stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f'{receipt["status"]} {receipt["case_passed"]}/{receipt["case_total"]} cases; {args.output}')
    return int(receipt["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(main())
