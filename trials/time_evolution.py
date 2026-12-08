"""Fixed adaptive scalar and vector decay trials. Run inside the numerical fixture profile."""

import json
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asc.dev_time_evolution import LEVELS, MAX_NFEV, REPEATS, check_request, check_trajectory, request_for
from asc.numerical_arrays import array, binding


class EvaluationLimit(Exception):
    """The fixed RHS callback budget was exhausted before the next evaluation."""


def solve_decay(req, budget=MAX_NFEV):
    """Run the allowlisted, autonomous, dimensionless fixed decay model with dense output."""
    check_request(req)
    if type(budget) is not int or budget not in (4, MAX_NFEV):
        raise ValueError("UNSUPPORTED_RHS_BUDGET")
    import numpy as np
    from scipy.integrate import solve_ivp

    rates = np.array(req["rate"]["values"], dtype=np.float64)
    calls = 0

    def decay(_t, y):
        nonlocal calls
        if calls >= budget:
            raise EvaluationLimit(calls)
        calls += 1
        return -rates * y

    started = perf_counter_ns()
    sol = solve_ivp(decay, (0.0, 1.0), req["initial_state"]["values"], method="RK45",
                    dense_output=True, atol=req["atol"]["values"], rtol=req["rtol"])
    if sol.status != 0 or sol.t[-1] != 1.0:
        raise ValueError("decay solver failed to reach the final time")
    time = req["observation_time"]
    sampled = sol.sol(time["values"]).T
    state = array(list(sampled.shape), ["time", "component"], sampled.ravel().tolist())
    elapsed = perf_counter_ns() - started
    trace = {
        "status": "REACHED_END", "accepted_mesh": sol.t.tolist(), "accepted_steps": len(sol.t)-1,
        "rejected_steps": "UNKNOWN", "nfev": sol.nfev, "observed_rhs_calls": calls,
        "njev": sol.njev, "nlu": sol.nlu,
    }
    return state, trace, elapsed


def negative_controls():
    """Exercise genuine adaptive-solver failure and an enforced RHS budget on fixed fixtures."""
    from scipy.integrate import solve_ivp

    # y(0)=1, y'=y² blows up at t=1; the requested endpoint t=2 is unreachable.
    calls = 0

    def growth(_t, y):
        nonlocal calls
        if calls >= MAX_NFEV:
            raise EvaluationLimit(calls)
        calls += 1
        return y*y

    sol = solve_ivp(growth, (0.0, 2.0), [1.0], method="RK45", atol=1e-9, rtol=1e-6)
    if sol.status != -1 or sol.success or sol.t[-1] >= 2 or sol.nfev != calls:
        raise ValueError("singular fixture did not produce a failed integration")
    try:
        solve_decay(request_for("scalar", 0), budget=4)
    except EvaluationLimit as exc:
        completed = exc.args[0]
    else:
        raise ValueError("RHS budget did not stop the integration")
    return {
        "finite_time_singularity": {"status": "SOLVER_FAILED", "scipy_status": sol.status,
            "reason": sol.message, "requested_end": 2.0, "last_accepted_time": float(sol.t[-1]),
            "accepted_steps": len(sol.t)-1, "nfev": sol.nfev, "observed_rhs_calls": calls,
            "rejected_steps": "UNKNOWN", "accepted_trajectory": None},
        "evaluation_limit": {"status": "RHS_BUDGET_EXCEEDED", "budget": 4,
                             "completed_rhs_calls": completed, "accepted_trajectory": None},
    }


def run():
    """Compute six fixed fixture/refinement combinations three times, retaining every trajectory."""
    import numpy
    import scipy

    if (numpy.__version__, scipy.__version__) != ("2.5.5", "1.18.1"):
        raise ValueError("locked numerical trial versions required")
    start, cpu = perf_counter_ns(), process_time_ns()
    models = {}
    for model in ("scalar", "vector"):
        samples = []
        for _ in range(REPEATS):
            previous_errors = None
            for level in range(len(LEVELS)):
                req = request_for(model, level)
                state, trace, elapsed = solve_decay(req)
                tick = perf_counter_ns()
                errors = check_trajectory(model, level, req["observation_time"], state)
                verified = perf_counter_ns() - tick
                new_errors = [float(errors[k]) for k in ("max_absolute_error", "max_relative_error")]
                if previous_errors and not all(x < y for x, y in zip(new_errors, previous_errors)):
                    raise ValueError("global error did not improve across this refinement")
                previous_errors = new_errors
                samples.append({"request": req, "request_sha256": binding(req),
                                "time": req["observation_time"], "state": state, "trace": trace,
                                "errors": errors, "solver_wall_ns": elapsed, "verification_wall_ns": verified})
        models[model] = samples
    controls = negative_controls()
    return {"schema": "ASC-F2-DECAY-1", "status": "PASS", "scipy": scipy.__version__,
            "numpy": numpy.__version__, "models": models, "repeats": REPEATS, "controls": controls,
            "work_wall_ns": perf_counter_ns()-start, "work_cpu_ns": process_time_ns()-cpu,
            "physical_consistency": "NOT_APPLICABLE", "empirical_confirmation": "NOT_APPLICABLE"}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":"), allow_nan=False))
