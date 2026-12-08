"""Execute the bounded exact polynomial and matrix examples on the pinned interpreter."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.local import make_request
from asc.local_kernel import compute, decode_local, verify
from check_runtime import observed_runtime, verify_runtime
from resume import git
from validate_state import load


def integer(n):
    return {"type": "integer", "value": str(n)}


def rational(n, d=1):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}


def poly(*entries, output=False):
    encode = rational if output else integer
    return {"type": "polynomial", "coefficients": [encode(v) for v in entries]}


def matrix(rows, *, output=False):
    encode = rational if output else integer
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[encode(v) for v in row] for row in rows]}


def kernel_examples():
    """Return the dimensionless revision-1 cases with independently hand-derived outputs."""
    p, q = poly(1, 2), poly(-1, 1)
    for op, args, out in (
        ("add", {"a": p, "b": q}, poly(0, 3, output=True)),
        ("subtract", {"a": p, "b": q}, poly(2, 1, output=True)),
        ("multiply", {"a": p, "b": q}, poly(-1, -1, 2, output=True)),
        ("evaluate", {"a": p, "b": rational(1, 2)}, rational(2)),
        ("differentiate", {"a": poly(3, 0, -2)}, poly(0, -4, output=True)),
        ("integrate_definite", {"a": poly(*([0] * 32 + [1])), "lower": integer(0), "upper": integer(1)}, rational(1, 33)),
        ("integrate", {"a": poly(-2, 0, 1)},
         {"type": "polynomial", "coefficients": [rational(0), rational(-2), rational(0), rational(1, 3)]}),
    ):
        yield "math.polynomial." + op, args, out
    a, b = matrix([[1, 2], [0, 1]]), matrix([[2, 0], [1, 3]])
    for op, args, out in (
        ("add", {"a": a, "b": b}, [[3, 2], [1, 4]]),
        ("subtract", {"a": a, "b": b}, [[-1, 2], [-1, -2]]),
        ("multiply", {"a": a, "b": b}, [[4, 6], [1, 3]]),
        ("transpose", {"a": a}, [[1, 0], [2, 1]]),
        ("inverse", {"a": a}, [[1, -2], [0, 1]]),
        ("solve", {"a": a, "b": b}, [[0, -6], [1, 3]]),
    ):
        yield "math.matrix." + op, args, matrix(out, output=True)
    # x + 2y = 3, y + z = 1, so (x,y,z) = (1,1,0) + z*(2,-1,1).
    yield "math.matrix.solve_general", {
        "a": matrix([[1, 2, 0], [0, 1, 1]]), "b": matrix([[3], [1]]),
    }, {
        "type": "linear_solution", "classification": "AFFINE", "rank": 2, "augmented_rank": 2,
        "free_columns": [2], "particular": matrix([[1], [1], [0]], output=True),
        "nullspace_basis": [matrix([[2], [-1], [1]], output=True)],
    }
    yield "math.matrix.determinant", {"a": b}, rational(6)
    yield "math.matrix.rank", {"a": matrix([[1, 2], [-2, -4]])}, integer(1)


def versioned_kernel_examples():
    """Exercise the default contracts and the opt-in inconsistency certificate."""
    for name, args, expected in kernel_examples():
        yield name, "1", args, expected
    yield "math.matrix.solve_general", "2", {"a": matrix([[1], [2]]), "b": matrix([[1], [3]])}, {
        "type": "linear_solution", "classification": "INCONSISTENT", "rank": 1, "augmented_rank": 2,
        "particular": None, "nullspace_basis": [], "free_columns": [],
        "inconsistency_witness": matrix([[-2], [1]], output=True),
    }


def main():
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    rows = []
    for name, revision, args, expected in versioned_kernel_examples():
        request = decode_local(make_request(name, args, capability_revision=revision))
        value = compute(request)
        passed = value == expected and verify(request, value)
        rows.append({"id": name, "revision": revision, "arguments": args, "expected": expected,
                     "output": value, "passed": passed})
    passed = all(row["passed"] for row in rows)
    print(json.dumps({"checkout_revision": git(["rev-parse", "HEAD"])["value"], "runtime": runtime,
                      "scope": "DIRECT_TRUSTED_DEVELOPMENT", "passed": passed, "cases": rows},
                     sort_keys=True, separators=(",", ":")))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
