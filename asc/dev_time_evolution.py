"""Dimensionless fixed IVP contracts and an independent decimal trajectory check."""

from decimal import Decimal, ROUND_HALF_EVEN, localcontext
import math

from .numerical_arrays import array, binding, unpack


TIMES = (0.0, 0.25, 0.5, 0.75, 1.0)
# Solver local tolerance and separately prescribed absolute/relative global error limits.
LEVELS = (
    ("coarse", 1e-3, 1e-6, "0.002", "0.01"),
    ("medium", 1e-6, 1e-9, "0.000003", "0.00002"),
    ("fine", 1e-9, 1e-12, "0.000000004", "0.00000003"),
)
MODELS = {
    "scalar": ((1.0,), (1.0,)),
    "vector": ((1.0, 4.0), (1.0, 0.125)),
}
MAX_NFEV = 8192
REPEATS = 3


def require(condition, message):
    if not condition:
        raise ValueError(message)


def request_for(model, level):
    """Return the fixed dimensionless decay IVP and local solver options for one fixture."""
    require(type(model) is str and model in MODELS and type(level) is int and 0 <= level < len(LEVELS),
            "unknown model or refinement")
    rates, initial = MODELS[model]
    name, rtol, atol, _, _ = LEVELS[level]
    return {
        "schema": "ASC-F2-DECAY-REQUEST-1", "model": model, "level": name,
        "method": "scipy.integrate.solve_ivp/RK45", "observation_time": array([5], ["time"], list(TIMES)),
        "initial_state": array([len(rates)], ["component"], list(initial)),
        "rate": array([len(rates)], ["component"], list(rates)),
        "rtol": rtol, "atol": array([len(rates)], ["component"], [atol * x for x in initial]),
        "max_rhs_evaluations": MAX_NFEV,
    }


def check_request(req):
    """Reject every request outside the six versioned coefficient, grid and tolerance fixtures."""
    if type(req) is dict and type(req.get("model")) is str and req["model"] in MODELS:
        for level, (name, *_) in enumerate(LEVELS):
            if req.get("level") == name and binding(req) == binding(request_for(req["model"], level)):
                return
    raise ValueError("UNSUPPORTED_DECAY_REQUEST")


def check_trajectory(model, level, time, state):
    """Check each observed binary64 value against a separate 80-digit exp(-rate*t) reference."""
    rates, initial = MODELS[model]
    n = len(rates)
    t_shape, times = unpack(time, ["time"])
    shape, values = unpack(state, ["time", "component"])
    require(t_shape == [5] and tuple(times) == TIMES and shape == [5, n], "trajectory grid or shape")
    require(tuple(values[:n]) == initial, "initial condition")
    require(all(value > 0.0 for value in values), "positivity")
    require(all(values[i] < values[i-n] for i in range(n, len(values))), "component monotonicity")
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 80, ROUND_HALF_EVEN
        abs_limit, rel_limit = map(Decimal, LEVELS[level][3:])
        max_abs = [Decimal(0)] * n
        max_rel = [Decimal(0)] * n
        absolute_errors, relative_errors = [], []
        for row, t in enumerate(times):
            for j, (rate, u0) in enumerate(zip(rates, initial, strict=True)):
                ref = Decimal.from_float(u0) * (-Decimal.from_float(rate) * Decimal.from_float(t)).exp()
                actual = Decimal.from_float(values[row*n+j])
                error = abs(actual - ref)
                relative = error / ref
                # Even after exp and the dyadic rescaling, rounding affects these
                # positive values by < 1e-77 absolute. Reserve 1e-74 at acceptance.
                require(error + Decimal("1e-74") <= abs_limit and
                        (error + Decimal("1e-74")) / (ref - Decimal("1e-74")) <= rel_limit,
                        "analytic global error")
                absolute_errors.append(format(error, ".12e") if error else "0")
                relative_errors.append(format(relative, ".12e") if relative else "0")
                max_abs[j] = max(max_abs[j], error)
                max_rel[j] = max(max_rel[j], relative)
    return {
        "reference": "decimal80_exp", "absolute_limit": str(abs_limit), "relative_limit": str(rel_limit),
        "absolute_errors_time_major": absolute_errors, "relative_errors_time_major": relative_errors,
        "max_abs_by_component": [str(x) for x in max_abs],
        "max_rel_by_component": [str(x) for x in max_rel],
        "max_absolute_error": str(max(max_abs)), "max_relative_error": str(max(max_rel)),
        "positivity": "PASS", "monotonicity": "PASS", "initial_condition": "PASS",
    }


def positive_count(value, ceiling=2**63-1):
    return type(value) is int and 0 < value <= ceiling


def check_sample(model, level, sample):
    """Recompute trajectory diagnostics and validate mesh, function counts and fixture binding."""
    req = request_for(model, level)
    require(set(sample) == {"request", "request_sha256", "time", "state", "trace", "errors",
                            "solver_wall_ns", "verification_wall_ns"}, "sample fields")
    require(binding(sample["request"]) == binding(req) == sample["request_sha256"], "fixed request binding")
    metrics = check_trajectory(model, level, sample["time"], sample["state"])
    require(metrics == sample["errors"], "stored trajectory error")
    trace = sample["trace"]
    require(set(trace) == {"status", "accepted_mesh", "accepted_steps", "rejected_steps", "nfev",
                           "observed_rhs_calls", "njev", "nlu"}, "solver trace fields")
    mesh = trace["accepted_mesh"]
    require(type(mesh) is list and 2 <= len(mesh) <= 257 and
            all(type(t) is float and math.isfinite(t) for t in mesh), "adaptive mesh representation")
    require(mesh[0] == 0.0 and mesh[-1] == 1.0 and all(a < b for a, b in zip(mesh, mesh[1:])),
            "adaptive mesh interval")
    require(trace["status"] == "REACHED_END" and trace["rejected_steps"] == "UNKNOWN" and
            positive_count(trace["accepted_steps"], 256) and trace["accepted_steps"] == len(mesh)-1 and
            positive_count(trace["nfev"], MAX_NFEV) and type(trace["observed_rhs_calls"]) is int and
            trace["nfev"] == trace["observed_rhs_calls"] and trace["nfev"] >= trace["accepted_steps"] and
            type(trace["njev"]) is int and type(trace["nlu"]) is int and trace["njev"] == trace["nlu"] == 0,
            "RK45 observations")
    require(positive_count(sample["solver_wall_ns"]) and positive_count(sample["verification_wall_ns"]), "sample timing")
    return metrics
