"""Manufactured rational families and independent error certificates for fixed F1 fixtures."""
from fractions import Fraction as Q
import math
from typing import NamedTuple

from asc.numerical_arrays import array, binding, matvec_bounds, unpack, vector_inf_norm

TRIAL = "ASC-F1-DENSE-SOLVE-2"
REPEATS = 3
ABS_TOL = Q(1, 10**13)
REL_TOL = Q(1, 10**12)
MAX_CONDITION = 10**8


class Fixture(NamedTuple):
    name: str
    family: str
    n: int
    nrhs: int = 1
    transform: str = "identity"
    expected: str = "OK"


FIXTURES = (
    *(Fixture(f"spd_{n}", "spd", n, 2) for n in (8, 16, 32, 64)),
    Fixture("bidiagonal", "triangular", 32),
    Fixture("general", "general", 16, 2),
    Fixture("general_row_permutation", "general", 16, 2, "reverse_rows"),
    Fixture("general_row_scaling", "general", 16, 2, "scale_rows"),
    Fixture("rounded_diagonal", "rounded", 8),
    Fixture("wide_diagonal", "wide", 16),
    Fixture("zero_rhs", "zero", 8),
    Fixture("singular", "singular", 16, expected="SINGULAR"),
    Fixture("near_singular", "ill", 16, expected="ILL_CONDITIONED"),
    Fixture("input_underflow", "underflow", 8, expected="INPUT_UNDERFLOW"),
    Fixture("input_overflow", "overflow", 8, expected="INPUT_OVERFLOW"),
    Fixture("output_underflow", "solution_underflow", 8, expected="RESULT_UNDERFLOW"),
    Fixture("output_overflow", "solution_overflow", 8, expected="NONFINITE_RESULT"),
)


def matrix(nrows, ncols, get):
    return [[get(i, j) for j in range(ncols)] for i in range(nrows)]


def norm_inf(rows):
    return max(sum(map(abs, row)) for row in rows)


def maxabs(values):
    return max(map(abs, values))


def rounded(value):
    """Map exact input to nearest binary64, rejecting overflow and nonzero-to-zero."""
    try:
        f = float(value)
    except OverflowError:
        raise ValueError("INPUT_OVERFLOW") from None
    if not math.isfinite(f):
        raise ValueError("INPUT_OVERFLOW")
    if not f and value:
        raise ValueError("INPUT_UNDERFLOW")
    return f


def rational_problem(f):
    """Construct A,b,x* over rationals. Reversal and row scaling preserve x*."""
    n, k = f.n, f.nrhs
    base = matrix(n, k, lambda i, j: Q((i * (j + 2) + 3 * j) % 13 - 6, 8))
    if f.family in ("spd", "general"):
        # I + 1 v^T/n; inverse I - 1 v^T/(n + sum(v)).
        v = [1 if f.family == "spd" else 1 + i % 2 for i in range(n)]
        a = matrix(n, n, lambda i, j: Q(i == j) + Q(v[j], n))
        inverse = matrix(n, n, lambda i, j: Q(i == j) - Q(v[j], n + sum(v)))
    elif f.family == "triangular":
        a = matrix(n, n, lambda i, j: Q(2 * (i == j) - (i == j + 1)))
        inverse = matrix(n, n, lambda i, j: Q(1, 2**(i-j+1)) if i >= j else Q(0))
    else:
        d = [Q(1)] * n
        if f.family == "rounded":
            d = [Q(i + 1, 10) for i in range(n)]
            base = [[Q(3 + i, 7)] for i in range(n)]
        elif f.family == "wide":
            d = [Q(2)**(i - n//2) for i in range(n)]
        elif f.family == "zero":
            base = [[Q(0)] for _ in d]
        elif f.family == "singular":
            d[-1] = Q(0)
        elif f.family == "ill":
            d[-1] = Q(1, 2**45)
            base = [[Q(1)] for _ in d]
        elif f.family == "underflow":
            d[-1] = Q(1, 2**1075)
        elif f.family == "overflow":
            d[-1] = Q(2**1100)
        elif f.family == "solution_underflow":
            d = [Q(2**500)] * n
            base[-1] = [Q(1, 2**1076)]
        elif f.family == "solution_overflow":
            d[-1] = Q(1, 2**1022)
            base[-1] = [Q(2**1024)]
        else:
            raise ValueError("UNKNOWN_FIXTURE")
        a = matrix(n, n, lambda i, j: d[i] if i == j else Q(0))
        inverse = None if not all(d) else matrix(n, n, lambda i, j: 1/d[i] if i == j else Q(0))
    b = matrix(n, k, lambda i, j: sum(aij*row[j] for aij, row in zip(a[i], base) if aij))
    if f.transform == "reverse_rows":
        a.reverse()
        b.reverse()
        inverse = [row[::-1] for row in inverse]
    elif f.transform == "scale_rows":
        factors = [Q(2)**(i - n//2) for i in range(n)]
        a = [[v*m for v in row] for row, m in zip(a, factors)]
        b = [[v*m for v in row] for row, m in zip(b, factors)]
        inverse = [[v/m for v, m in zip(row, factors)] for row in inverse]
    return a, b, base, inverse


def pack(rows, axes):
    return array([len(rows), len(rows[0])], axes, [rounded(x) for row in rows for x in row])


def problem(f):
    a, b, source_x, inverse = rational_problem(f)
    A, B = pack(a, ["equation", "unknown"]), pack(b, ["equation", "rhs"])
    a64 = [[Q(x) for x in A["values"][i:i+f.n]] for i in range(0, f.n**2, f.n)]
    b64 = [[Q(x) for x in B["values"][i:i+f.nrhs]] for i in range(0, f.n*f.nrhs, f.nrhs)]
    actual_x = source_x
    if f.family == "rounded":
        actual_x = [[row[0]/a64[i][i]] for i, row in enumerate(b64)]
        inverse = matrix(f.n, f.n, lambda i, j: 1/a64[i][i] if i == j else Q(0))
    condition = None if inverse is None else norm_inf(a64) * norm_inf(inverse)
    return {"a": A, "b": B, "a64": a64, "b64": b64, "source_a": a, "source_b": b,
            "source_x": source_x, "actual_x": actual_x, "condition": condition,
            "request_sha256": binding({"contract": TRIAL, "a": A, "b": B, "op": "dense_solve",
                                      "policy": "fixed-inf-v1"})}


def ratio(value, denominator):
    """Encode exact relative error, with 0/0 := 0 and positive/0 unbounded."""
    if not denominator:
        return "0" if not value else "UNBOUNDED"
    return str(value/denominator)


def certificate(p, result):
    """Independently reapply A using exact integer-ratio arithmetic, one RHS at a time."""
    shape, values = unpack(result, ["unknown", "rhs"])
    n, k = p["b"]["shape"]
    if shape != [n, k]:
        raise ValueError("RESULT_SHAPE")
    a, b = p["a64"], p["b64"]
    vals = [Q(x) for x in values]
    results = []
    norm_a = norm_inf(a)
    for j in range(k):
        x = vals[j::k]
        rhs = [row[j] for row in b]
        exact = [row[j] for row in p["actual_x"]]
        source = [row[j] for row in p["source_x"]]
        r = maxabs(sum(v*w for v, w in zip(row, x) if v) - bi for row, bi in zip(a, rhs))
        scale = norm_a * maxabs(x) + maxabs(rhs)
        orig_r = maxabs(sum(v*w for v, w in zip(row, x) if v) - row_b[j]
                        for row, row_b in zip(p["source_a"], p["source_b"]))
        forward = maxabs(v-w for v, w in zip(x, exact))
        source_forward = maxabs(v-w for v, w in zip(x, source))
        residual_limit = ABS_TOL + REL_TOL * scale
        forward_limit = ABS_TOL + REL_TOL * maxabs(exact)
        results.append({"residual": str(r), "relative_residual": ratio(r, maxabs(rhs)),
                        "source_residual": str(orig_r), "scale": str(scale),
                        "backward_error": ratio(r, scale), "forward_error": str(forward),
                        "relative_forward_error": ratio(forward, maxabs(exact)),
                        "original_forward_error": str(source_forward),
                        "original_relative_forward_error": ratio(source_forward, maxabs(source)),
                        "input_solution_displacement": str(maxabs(v-w for v, w in zip(exact, source))),
                        "residual_limit": str(residual_limit), "forward_limit": str(forward_limit),
                        "residual_pass": r <= residual_limit, "forward_pass": forward <= forward_limit,
                        "original_forward_pass": source_forward <= ABS_TOL + REL_TOL * maxabs(source)})
    return results


def outward_residual(p, result):
    """Enclose true binary input residuals using adjacent floats after each product and sum."""
    shape, x = unpack(result, ["unknown", "rhs"])
    n, k = p["b"]["shape"]
    if shape != [n, k]:
        raise ValueError("RESULT_SHAPE")
    b = p["b"]["values"]
    uppers = []
    for j in range(k):
        column = array([n], ["unknown"], x[j::k])
        rhs = array([n], ["equation"], b[j::k])
        bounds = matvec_bounds(p["a"], column, subtract=rhs)
        uppers.append(max(vector_inf_norm(v, "equation")["values"][0] for v in bounds.values()))
    return uppers


def ill_condition_example():
    """A controlled wrong vector has a small residual but unit forward error."""
    p = problem(next(f for f in FIXTURES if f.family == "ill"))
    n = len(p["a64"])
    candidate = array([n, 1], ["unknown", "rhs"], [1.]*(n-1) + [0.])
    return {"candidate": candidate, "condition_inf_exact": str(p["condition"]),
            "checks": certificate(p, candidate)[0]}
