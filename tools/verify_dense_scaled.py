"""Replay bounded dense trial outputs without NumPy using exact and outward-rounded arithmetic."""
import argparse
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.numerical_arrays import binding
from trials.dense_scaled_cases import (
    FIXTURES, REPEATS, TRIAL, certificate, ill_condition_example, outward_residual, problem,
)


def require(condition, description):
    if not condition:
        raise ValueError(description)


def elapsed(value):
    return type(value) is int and value >= 0


def verify_case(f, row):
    """Check one retained fixture against its independent manufactured system and bounds."""
    fixed = {"case", "fixture_setup_ns", "solve_and_condition_ns", "status", "result"}
    native = {"request_sha256", "repeat_bindings", "condition_inf", "condition_inf_reference"}
    verified = {"certificate", "rational_verification_ns", "outward_residual_upper", "interval_verification_ns"}
    require(type(row) is dict and row.get("case") == f.name and row.get("status") == f.expected
            and elapsed(row.get("fixture_setup_ns")), f"FIXTURE:{f.name}")
    try:
        p = problem(f)
    except ValueError as exc:
        require(str(exc) == f.expected and set(row) == fixed and row["result"] is None
                and row["solve_and_condition_ns"] == [], "REPRESENTATION_REJECTION")
        return
    require(set(row) == (fixed | native | (verified if f.expected == "OK" else set())), "CASE_FIELDS")
    require(row["request_sha256"] == p["request_sha256"] and type(row["solve_and_condition_ns"]) is list
            and len(row["solve_and_condition_ns"]) == REPEATS and all(map(elapsed, row["solve_and_condition_ns"])),
            "INPUT_OR_COST")
    condition = row["condition_inf"]
    digest = binding({"status": f.expected, "result": row["result"], "condition_inf": condition})
    require(row["repeat_bindings"] == [digest] * REPEATS, "REPEAT_BINDING")
    ref = p["condition"]
    require(row["condition_inf_reference"] == (str(ref) if ref is not None else None), "CONDITION_REFERENCE")
    if f.expected in ("SINGULAR", "NONFINITE_RESULT"):
        require(row["result"] is None and condition is None, "REJECTION_OUTPUT")
        if f.expected == "SINGULAR":
            require(any(not any(r) for r in p["a64"]), "SINGULAR_REFERENCE")
        else:
            require(max(abs(v) for r in p["actual_x"] for v in r) > Q(sys.float_info.max),
                    "SOLUTION_OVERFLOW_REFERENCE")
        return
    require(type(condition) is float and math.isfinite(condition)
            and abs(Q(condition) - ref) <= ref * Q(1, 10**11), "CONDITION_ESTIMATE")
    if f.expected == "ILL_CONDITIONED":
        require(row["result"] is None and ref > 10**8, "CONDITION_REJECTION")
        return
    if f.expected == "RESULT_UNDERFLOW":
        require(row["result"] is None and any(0 < abs(v) <= Q(1, 2**1075)
                for r in p["actual_x"] for v in r), "SOLUTION_UNDERFLOW_REFERENCE")
        return
    checks = certificate(p, row["result"])
    upper = outward_residual(p, row["result"])
    require(binding(checks) == binding(row["certificate"]) and binding(upper) == binding(row["outward_residual_upper"]),
            "ALTERED_CERTIFICATE")
    require(all(c["residual_pass"] and c["forward_pass"] and c["original_forward_pass"]
                and Q(c["residual"]) <= Q(u) <= Q(c["residual_limit"]) for c, u in zip(checks, upper, strict=True)),
            "ERROR_BOUND")
    require(elapsed(row["rational_verification_ns"]) and elapsed(row["interval_verification_ns"]), "VERIFY_COST")


def verify(report):
    """Raise ValueError on a changed input binding, certificate, fixture or failure disposition."""
    require(type(report) is dict and set(report) == {
        "schema", "numpy_version", "repeats", "cases", "ill_condition_counterexample", "scientific_scope",
        "wall_before_replay_ns", "status"}, "REPORT_FIELDS")
    require(report["schema"] == TRIAL and report["numpy_version"] == "2.5.5" and report["status"] == "PASS"
            and type(report["repeats"]) is int and report["repeats"] == REPEATS
            and elapsed(report["wall_before_replay_ns"])
            and report["scientific_scope"] == {"physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE"},
            "TRIAL_IDENTITY")
    require(type(report["cases"]) is list and len(report["cases"]) == len(FIXTURES), "CASES")
    for f, row in zip(FIXTURES, report["cases"], strict=True):
        verify_case(f, row)
    measured = sum(c["fixture_setup_ns"] + sum(c["solve_and_condition_ns"])
                   + c.get("rational_verification_ns", 0) + c.get("interval_verification_ns", 0)
                   for c in report["cases"])
    require(measured <= report["wall_before_replay_ns"], "TIMING_SUM")
    example = ill_condition_example()
    require(binding(example) == binding(report["ill_condition_counterexample"]) and
            example["checks"]["residual_pass"] and not example["checks"]["forward_pass"], "COUNTEREXAMPLE")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        if args.report.stat().st_size > 2**21:
            raise ValueError("REPLAY_SIZE")
        from asc.contracts import unique_object
        report = json.loads(args.report.read_bytes(), object_pairs_hook=unique_object)
        verify(report)
        status = {"status": "VERIFIED", "cases": len(FIXTURES), "execution_authenticity": "UNKNOWN"}
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        status = {"status": "FAIL", "reason": str(exc)[:160]}
    print(json.dumps(status, sort_keys=True))
    return int(status["status"] != "VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
