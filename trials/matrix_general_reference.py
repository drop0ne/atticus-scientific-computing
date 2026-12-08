"""Compare trusted general linear-system fixtures with the hash-locked SymPy trial."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import sympy as sp

# The trial launcher uses isolated mode, which removes the checkout from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.dev_matrix import compute_matrix, verify_matrix

TRIAL = "ASC-MATRIX-GENERAL-REFERENCE-001"


def matrix_wire(matrix):
    """Encode an exact SymPy matrix as ASC rational cells, including integers."""
    return {"type": "matrix", "rows": matrix.rows, "columns": matrix.cols,
            "values": [[{"type": "rational", "numerator": str(x.p), "denominator": str(x.q)}
                        for x in matrix.row(i)] for i in range(matrix.rows)]}


def fixtures():
    """Pair four exact matrices per shape with a consistent and a perturbed RHS."""
    for m in range(1, 5):
        for n in range(1, 5):
            point = sp.Matrix([sp.Rational((-1)**j * (j + 2), j + 3) for j in range(n)])
            matrices = {
                "vandermonde": sp.Matrix(m, n, lambda i, j: sp.Rational(i + 1, i + 2)**j),
                "outer_product": sp.Matrix(m, n, lambda i, j: (
                    0 if j == 0 and n > 1 else sp.Rational((i + 1) * (j + 1), (i + 2) * (j + 3)))),
                "staggered": sp.Matrix(m, n, lambda i, j: (
                    sp.Rational(j + 1, i + 1) if (i + 2*j) % 4 == 2 else 0)),
                "zero": sp.zeros(m, n),
            }
            for name, a in matrices.items():
                rhs = a * point
                changed = rhs.copy()
                changed[m - 1] += sp.Rational(3, 7)
                for label, b in (("consistent", rhs), ("perturbed", changed)):
                    yield f"{m}x{n}/{name}/{label}", a, b


def reference(a, b):
    """Recover canonical affine data from linsolve's exact parameterized set."""
    variables = sp.symbols(f"x:{a.cols}")
    solution = sp.linsolve((a, b), variables)
    result = {"type": "linear_solution", "classification": "INCONSISTENT",
              "rank": a.rank(), "augmented_rank": a.row_join(b).rank(),
              "free_columns": [], "particular": None, "nullspace_basis": []}
    if solution == sp.EmptySet:
        return result
    formulas, = solution
    vector = sp.Matrix(formulas)
    free = [j for j, variable in enumerate(variables) if variable in vector.free_symbols]
    result.update(classification="AFFINE" if free else "UNIQUE", free_columns=free,
                  particular=matrix_wire(vector.subs(dict.fromkeys(variables, 0))),
                  nullspace_basis=[matrix_wire(vector.diff(variables[j])) for j in free])
    return result


def main():
    """Fail on the first mismatch; emit deterministic counts and a fixture/result digest."""
    classes = Counter()
    shapes = Counter()
    digest = hashlib.sha256()
    certified = 0
    for name, a, b in fixtures():
        left, right = matrix_wire(a), matrix_wire(b)
        expected = reference(a, b)
        observed = compute_matrix("solve_general", left, right)
        if observed != expected or not verify_matrix("solve_general", left, right, observed):
            raise ValueError(f"{TRIAL} mismatch in {name}: expected {expected!r}, observed {observed!r}")
        updated = compute_matrix("solve_general", left, right, revision="2")
        if not verify_matrix("solve_general", left, right, updated, revision="2"):
            raise ValueError(f"{TRIAL} v2 verification failed in {name}")
        witness = updated.pop("inconsistency_witness")
        if updated != expected:
            raise ValueError(f"{TRIAL} v2 solution-set mismatch in {name}")
        if expected["classification"] == "INCONSISTENT":
            y = sp.Matrix([sp.Rational(row[0]["numerator"], row[0]["denominator"]) for row in witness["values"]])
            if y.T * a != sp.zeros(1, a.cols) or y.dot(b) != 1:
                raise ValueError(f"{TRIAL} v2 witness mismatch in {name}")
            certified += 1
        elif witness is not None:
            raise ValueError(f"{TRIAL} unexpected certificate for consistent {name}")
        classes[observed["classification"]] += 1
        shapes[a.rows, a.cols] += 1
        row = json.dumps([name, left, right, observed], sort_keys=True, separators=(",", ":"))
        digest.update((row + "\n").encode("ascii"))
    if len(shapes) != 16 or set(shapes.values()) != {8}:
        raise ValueError(f"{TRIAL} incomplete shape coverage: {shapes}")
    if classes != {"AFFINE": 60, "INCONSISTENT": 43, "UNIQUE": 25}:
        raise ValueError(f"{TRIAL} unexpected fixture classifications: {classes}")
    print(json.dumps({"trial": TRIAL, "status": "PASS", "sympy": sp.__version__,
                      "normalized_witnesses_verified": certified, "shapes": len(shapes), "cases": sum(classes.values()), "classifications": classes,
                      "fixture_result_sha256": digest.hexdigest(), "production_enabled": False}, sort_keys=True))


if __name__ == "__main__":
    main()
