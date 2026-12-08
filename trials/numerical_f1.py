"""Trusted dense binary64 solve trial. Inputs and references are public synthetic fixtures."""
from fractions import Fraction as Q
import json
import math
from pathlib import Path
import sys
from time import perf_counter_ns

MAX_DIM = 4
MAX_MAGNITUDE = 2**20
MAX_CONDITION = 1e8
MAX_TOLERANCE = 1e-6


class Rejected(ValueError):
    """Stable trial contract failure code."""


def array(shape, values):
    """Encode a row-major binary64 array."""
    return {"dtype": "float64", "shape": shape, "values": values}


def scalar(value):
    """Encode a dimensionless binary64 scalar."""
    return {"dtype": "float64", "value": value}


def finite(value, limit):
    if type(value) not in (int, float) or not -limit <= value <= limit:
        raise Rejected("INVALID_NUMBER")
    return float(value)


def unpack_array(item, rank):
    """Validate the bounded shape and count before native allocation."""
    if type(item) is not dict or set(item) != {"dtype", "shape", "values"} or item["dtype"] != "float64":
        raise Rejected("ARRAY_TYPE")
    shape = item["shape"]
    if type(shape) is not list or len(shape) != rank or any(type(n) is not int or not 1 <= n <= MAX_DIM for n in shape):
        raise Rejected("SHAPE")
    values = item["values"]
    if type(values) is not list or len(values) != math.prod(shape):
        raise Rejected("SHAPE")
    return shape, [finite(v, MAX_MAGNITUDE) for v in values]


def unpack_tolerance(item):
    if type(item) is not dict or set(item) != {"dtype", "value"} or item["dtype"] != "float64":
        raise Rejected("TOLERANCE")
    value = item["value"]
    if type(value) not in (int, float) or not 0 <= value <= MAX_TOLERANCE:
        raise Rejected("TOLERANCE")
    return Q(float(value))


def residual(a, b, x):
    """Return exact infinity-norm residual and scaling for the rounded binary64 system."""
    rows = [[Q(v) for v in row] for row in a]
    point = [Q(v) for v in x]
    rhs = [Q(v) for v in b]
    norm = max(abs(sum(v*w for v, w in zip(row, point)) - h) for row, h in zip(rows, rhs))
    scale = max(sum(map(abs, row)) for row in rows)*max(map(abs, point)) + max(map(abs, rhs))
    return norm, scale


def solve(request):
    """Solve a single finite square system; separately check its numerical acceptance."""
    import numpy as np

    record = {"status": "PENDING", "execution": "NOT_RUN", "residual_check": "NOT_RUN"}
    try:
        if type(request) is not dict or set(request) != {"a", "b", "atol", "rtol"}:
            raise Rejected("REQUEST")
        shape, values = unpack_array(request["a"], 2)
        rhs_shape, rhs = unpack_array(request["b"], 1)
        if shape[0] != shape[1] or rhs_shape[0] != shape[0]:
            raise Rejected("SHAPE")
        atol, rtol = map(unpack_tolerance, (request["atol"], request["rtol"]))
        a = np.asarray(values, dtype=np.float64).reshape(shape)
        b = np.asarray(rhs, dtype=np.float64)
        record["execution"] = "STARTED"
        start = perf_counter_ns()
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                x = np.linalg.solve(a, b)
                condition = float(np.linalg.cond(a, np.inf))
        except np.linalg.LinAlgError:
            record["execution"] = "REJECTED"
            raise Rejected("LINALG_ERROR") from None
        except FloatingPointError:
            record["execution"] = "REJECTED"
            raise Rejected("NONFINITE_NATIVE") from None
        finally:
            record["solve_and_condition_wall_ns"] = perf_counter_ns() - start
        record["execution"] = "PASS"
        if not np.isfinite(x).all() or not math.isfinite(condition):
            raise Rejected("NONFINITE_NATIVE")
        record["condition_inf"] = scalar(condition)
        if condition > MAX_CONDITION:
            raise Rejected("ILL_CONDITIONED")
        start = perf_counter_ns()
        norm, scale = residual(a.tolist(), rhs, x.tolist())
        limit = atol + rtol*scale
        record["residual"] = {
            "norm_inf_exact": str(norm), "scale_exact": str(scale), "limit_exact": str(limit),
            "backward_error_exact": str(norm/scale if scale else Q(0)),
        }
        record["residual_verification_wall_ns"] = perf_counter_ns() - start
        record["residual_check"] = "PASS" if norm <= limit else "FAIL"
        if norm > limit:
            raise Rejected("RESIDUAL")
        record.update(status="OK", result=array(rhs_shape, x.tolist()))
    except Rejected as exc:
        record["status"] = str(exc)
    return record


def request(rows, rhs, *, atol=0.0, rtol=1e-14):
    return {"a": array([len(rows), len(rows[0])], [v for row in rows for v in row]),
            "b": array([len(rhs)], rhs), "atol": scalar(atol), "rtol": scalar(rtol)}


def exact_matrix(rows):
    def rational(v):
        v = Q(v)
        return {"type": "rational", "numerator": str(v.numerator), "denominator": str(v.denominator)}
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[rational(v) for v in row] for row in rows]}


def check_reference(req, output, analytic):
    """Check independent fixture solution, exact ASC solve and exact substitution."""
    from asc.dev_matrix import compute_matrix, verify_matrix

    n = req["a"]["shape"][0]
    values = req["a"]["values"]
    rows = [values[i*n:(i+1)*n] for i in range(n)]
    a, b = exact_matrix(rows), exact_matrix([[v] for v in req["b"]["values"]])
    exact = compute_matrix("solve", a, b)
    expected = exact_matrix([[v] for v in analytic])
    if (type(output) is not dict or set(output) != {"dtype", "shape", "values"} or output["dtype"] != "float64"
            or type(output["shape"]) is not list or output["shape"] != [n] or type(output["shape"][0]) is not int
            or type(output["values"]) is not list or len(output["values"]) != n
            or any(type(v) is not float or not math.isfinite(v) for v in output["values"])):
        return {"asc_exact_solve_verified": False, "forward_check": "FAIL", "error": "INVALID_OUTPUT"}
    error = max(abs(Q(v) - q) for v, q in zip(output["values"], analytic))
    limit = unpack_tolerance(req["atol"]) + unpack_tolerance(req["rtol"])*max(map(abs, analytic))
    return {"analytic_solution": [str(v) for v in analytic],
            "asc_exact_solve_verified": exact == expected and verify_matrix("solve", a, b, exact),
            "forward_error_inf_exact": str(error), "forward_limit_exact": str(limit),
            "forward_check": "PASS" if error <= limit else "FAIL"}


def fixtures():
    """Analytic systems, metamorphic transforms and adversarial contract boundaries."""
    S = [[3, 1], [1, 2]]
    expected = [Q(2, 5), Q(-1, 5)]
    base = request(S, [1, 0])
    yield "rounded", base, "OK", expected
    yield "row_swap", request(S[::-1], [0, 1]), "OK", expected
    yield "scaled_rhs", request(S, [2, 0]), "OK", [2*q for q in expected]
    yield "zero_rhs", request(S, [0, 0], rtol=0), "OK", [0, 0]
    yield "min_shape", request([[MAX_MAGNITUDE]], [1]), "OK", [Q(1, MAX_MAGNITUDE)]
    upper = [[2, 1, 0, 0], [0, -1, 2, 0], [0, 0, 3, 1], [0, 0, 0, 4]]
    yield "max_shape", request(upper, [0, 8, 5, -16]), "OK", [1, -2, 3, -4]
    yield "singular", request([[1, 2], [2, 4]], [1, 3]), "LINALG_ERROR", None
    yield "conditioning", request([[1, 0], [0, 2**-40]], [1, 2**-40]), "ILL_CONDITIONED", None
    yield "zero_tolerances", request(S, [1, 0], rtol=0), "RESIDUAL", None
    yield "rectangular", request([[1, 2]], [1]), "SHAPE", None
    yield "rhs_length", {**base, "b": array([1], [1])}, "SHAPE", None
    yield "oversized", {**base, "a": array([5, 5], [])}, "SHAPE", None
    yield "short_data", {**base, "a": array([2, 2], [1])}, "SHAPE", None
    yield "dtype", {**base, "a": {**base["a"], "dtype": "float32"}}, "ARRAY_TYPE", None
    yield "nan", {**base, "b": array([2], [float("nan"), 0])}, "INVALID_NUMBER", None
    yield "infinity", {**base, "b": array([2], [0, float("inf")])}, "INVALID_NUMBER", None
    yield "out_of_range", {**base, "b": array([2], [MAX_MAGNITUDE+1, 0])}, "INVALID_NUMBER", None
    yield "bool", {**base, "b": array([2], [True, 0])}, "INVALID_NUMBER", None
    yield "negative_tolerance", {**base, "atol": scalar(-1e-6)}, "TOLERANCE", None
    yield "large_tolerance", {**base, "rtol": scalar(1e-3)}, "TOLERANCE", None
    yield "unknown_field", {**base, "operator": "other"}, "REQUEST", None


def run():
    import numpy as np
    import ctypes
    import resource
    from time import process_time_ns

    start, cpu = perf_counter_ns(), process_time_ns()
    cases = []
    for name, req, expected_status, analytic in fixtures():
        report = solve(req)
        passed = report["status"] == expected_status
        if analytic is not None:
            tick = perf_counter_ns()
            ref = check_reference(req, report.get("result"), analytic)
            report["reference_verification_wall_ns"] = perf_counter_ns() - tick
            passed &= ref["asc_exact_solve_verified"] and ref["forward_check"] == "PASS"
            report["reference"] = ref
        else:
            passed &= "result" not in report
        if name == "rounded":
            # ||A||inf = 4, ||A^-1||inf = 4/5.
            passed &= math.isclose(report.get("condition_inf", {}).get("value", 0), 16/5, rel_tol=1e-14)
        cases.append({"case": name, "expected_status": expected_status, "passed": bool(passed), **report})
    req = request([[3, 1], [1, 2]], [1, 0])
    wrong = check_reference(req, array([2], [0.0, 0.0]), [Q(2, 5), Q(-1, 5)])
    norm, scale = residual([[3, 1], [1, 2]], [1, 0], [0.0, 0.0])
    mutation = wrong["forward_check"] == "FAIL" and norm > unpack_tolerance(req["rtol"])*scale
    lib = np.show_config(mode="dicts")["Build Dependencies"]["blas"]
    native = sorted({p.split()[-1].split("/")[-1] for p in Path("/proc/self/maps").read_text().splitlines()
                     if ".so" in p and "/" in p and " " not in p.split()[-1]})
    threads = len(list(Path("/proc/self/task").iterdir()))
    blas_library = Path(np.__file__).resolve().parents[1] / "numpy.libs/libscipy_openblas64_-4b78795a.so"
    get_threads = ctypes.CDLL(str(blas_library)).scipy_openblas_get_num_threads64_
    get_threads.argtypes = []
    get_threads.restype = ctypes.c_int
    blas_threads = get_threads()
    return {"trial": "ASC-F1-DENSE-SOLVE-1", "status": "PASS" if mutation and threads == blas_threads == 1 and all(c["passed"] for c in cases) else "FAIL",
            "cases": cases, "wrong_vector_rejected_by_residual_and_forward_checks": mutation,
            "numpy_version": np.__version__, "blas": {"name": lib["name"], "version": lib["version"], "configuration": lib["openblas configuration"]},
            "mapped_shared_object_basenames": native, "linux_threads_after_solve": threads, "openblas_threads_observed": blas_threads,
            "trial_wall_ns": perf_counter_ns()-start, "trial_cpu_ns": process_time_ns()-cpu,
            "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "physical_consistency": "NOT_APPLICABLE", "empirical_confirmation": "NOT_APPLICABLE",
            "production_admission": "HOLD", "untrusted_execution": "HOLD"}


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    print(json.dumps(run(), sort_keys=True, allow_nan=False))
