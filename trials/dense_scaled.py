"""Fixed trusted NumPy trial for scaled dense systems; execute directly or via the trial runner."""
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys
from time import perf_counter_ns

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.numerical_arrays import array, binding
from trials.dense_scaled_cases import (
    FIXTURES, MAX_CONDITION, REPEATS, TRIAL, certificate, ill_condition_example, outward_residual, problem,
)


def _native(np, a, b):
    with np.errstate(over="ignore", invalid="ignore", under="ignore", divide="ignore"):
        try:
            result = np.linalg.solve(a, b)
            if not np.isfinite(result).all():
                return "NONFINITE_RESULT", None, None
            condition = float(np.linalg.cond(a, np.inf))
        except np.linalg.LinAlgError:
            return "SINGULAR", None, None
    if not math.isfinite(condition):
        return "NONFINITE_RESULT", None, None
    if condition > MAX_CONDITION:
        return "ILL_CONDITIONED", None, condition
    return "OK", result, condition


def _case(np, fixture):
    tick = perf_counter_ns()
    row = {"case": fixture.name}
    try:
        p = problem(fixture)
    except ValueError as exc:
        if str(exc) not in ("INPUT_OVERFLOW", "INPUT_UNDERFLOW"):
            raise
        row.update(status=str(exc), fixture_setup_ns=perf_counter_ns()-tick,
                   solve_and_condition_ns=[], result=None)
        return row
    a = np.asarray(p["a"]["values"], dtype=np.float64).reshape(fixture.n, fixture.n)
    b = np.asarray(p["b"]["values"], dtype=np.float64).reshape(fixture.n, fixture.nrhs)
    row.update(request_sha256=p["request_sha256"], fixture_setup_ns=perf_counter_ns()-tick,
               solve_and_condition_ns=[], repeat_bindings=[])
    for _ in range(REPEATS):
        tick = perf_counter_ns()
        status, point, condition = _native(np, a, b)
        row["solve_and_condition_ns"].append(perf_counter_ns()-tick)
        output = None if point is None else array(list(point.shape), ["unknown", "rhs"], point.ravel().tolist())
        if output is not None and any(x == 0 and ref and abs(ref) <= Q(1, 2**1075)
                                      for x, ref in zip(output["values"], (v for r in p["actual_x"] for v in r))):
            status, output = "RESULT_UNDERFLOW", None
        row["repeat_bindings"].append(binding({"status": status, "result": output, "condition_inf": condition}))
    row.update(status=status, result=output, condition_inf=condition,
               condition_inf_reference=None if p["condition"] is None else str(p["condition"]))
    if output is not None:
        tick = perf_counter_ns()
        cert = certificate(p, output)
        row.update(certificate=cert, rational_verification_ns=perf_counter_ns()-tick)
        tick = perf_counter_ns()
        uppers = outward_residual(p, output)
        row.update(outward_residual_upper=uppers, interval_verification_ns=perf_counter_ns()-tick)
    return row


def run():
    """Return three NumPy solve/condition observations for each finite manufactured input."""
    import numpy as np
    from tools.verify_dense_scaled import verify

    start = perf_counter_ns()
    if np.__version__ != "2.5.5":
        raise ValueError("NUMPY_VERSION")
    cases = [_case(np, f) for f in FIXTURES]
    report = {"schema": TRIAL, "numpy_version": np.__version__, "repeats": REPEATS,
              "cases": cases, "ill_condition_counterexample": ill_condition_example(),
              "scientific_scope": {"physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE"},
              "wall_before_replay_ns": perf_counter_ns()-start, "status": "PASS"}
    verify(report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), allow_nan=False, separators=(",", ":"), sort_keys=True))
