# Exact rational matrices

Use `asc.dev_matrix.compute_matrix(operation, a, b=None)` for a reviewed, dimensionless matrix calculation. The result is a typed scalar, matrix, or `linear_solution` object describing all solutions. Use `verify_matrix(operation, a, b, output)` to check a candidate independently. For unary operations pass `None` as the verifier’s `b`. A malformed or incorrect candidate returns `False`. These are in-process Python functions.

A matrix has exactly four fields. `type` is `"matrix"`, `rows` and `columns` are integers from 1 to 4, and `values` is a row-major array with the declared shape. Input cells may be ASC integers or reduced rationals. Each numerator, denominator or integer magnitude has at most 128 ASCII decimal digits. A denominator must be positive. Every output matrix cell and determinant is a reduced typed rational, including whole values with denominator one. Rank is a typed nonnegative integer. All operations are exact over the rationals.

| Operation | Required input shapes | Result and verification |
| --- | --- | --- |
| `add`, `subtract` | Two equal-shaped matrices | Elementwise sum or difference. Undo the operation with the corresponding entry of B to recover A. |
| `multiply` | A is m×n and B is n×k | A product of shape m×k. Compute each candidate column independently as a linear combination of the columns of A. |
| `transpose` | A is m×n | Shape n×m, verified by index reversal for every entry. |
| `determinant` | Square A | Signed scalar. Compare the pivot-product result with the signed sum over permutations. A singular matrix has determinant zero. |
| `rank` | Any supported shape | Number of pivots. Independently find the largest nonzero minor. If every minor of positive order is zero, rank is zero. |
| `inverse` | Square, invertible A | Compute by reducing A next to an identity matrix. Check both products with the candidate inverse against the identity. |
| `solve` | A is square and invertible, B has as many rows as A | Solve AX = B, including several right-hand sides. Check that A has nonzero determinant and that AX equals B entry by entry. |
| `solve_general` | A is m×n and B is m×1 | Classify all rational solutions of Ax=b. Return ranks, a particular solution when consistent, and a canonical basis for an affine family. |

The kernel uses Python's standard-library `Fraction` for exact arithmetic. Pivoting swaps rows, including the corresponding right-hand sides, whenever a nonzero pivot lies below the current row. The minor-based verifier uses a separate determinant algorithm. Use `solve_general` for a rectangular or singular system with one right-hand side. Empty matrices are outside this revision.

## Example with a row swap

This example solves a two-equation system with A = [[0, 1/2], [3, 1]] and B = [[1], [5]]. The first equation gives y = 2 and the second gives x = 1.

```python
from asc.dev_matrix import compute_matrix, verify_matrix

def integer(value):
    return {"type": "integer", "value": str(value)}

half = {"type": "rational", "numerator": "1", "denominator": "2"}
a = {"type": "matrix", "rows": 2, "columns": 2,
     "values": [[integer(0), half], [integer(3), integer(1)]]}
b = {"type": "matrix", "rows": 2, "columns": 1,
     "values": [[integer(1)], [integer(5)]]}
solution = compute_matrix("solve", a, b)
assert verify_matrix("solve", a, b, solution)
assert [row[0]["numerator"] for row in solution["values"]] == ["1", "2"]
assert all(row[0]["denominator"] == "1" for row in solution["values"])
```

## Errors, bounds and evidence

The producer raises `asc.contracts.ContractError` for invalid encodings, unknown operations, wrong shapes or a singular solve or inverse. It raises `asc.dev_arithmetic.OutputLimitError` with `OUTPUT_LIMIT_EXCEEDED` if any **reduced output** exceeds the 128-digit component bound. Intermediate values can be larger. For example, a dot product can sum two products of opposite signs to a valid exact zero. An error returns no partial matrix.

Elimination takes cubic arithmetic work in the largest dimension when the right-hand side has comparable size. The independent rank check can enumerate all square minors, each using up to 4! permutation terms. The 4×4 dimension limit bounds this verification cost. Input and output magnitudes constrain representation size. In-process use supplies no OS-enforced deadline or memory limit.

From the repository root, run the tests with the project’s pinned CPython. The suite compares typed outputs against hand-derived matrices, mutates candidate results, exercises row swaps, deficient rank, singular equations with zero residual, malformed dimensions, and growth before and after reduction.

```sh
python -m unittest discover -s tests -p test_dev_matrix.py -v
```

[Kernel](../asc/dev_matrix.py) · [Independent verifier](../asc/dev_matrix_check.py) · [Executable fixtures](../tests/test_dev_matrix.py)

The [exact example runner](../tools/run_exact_kernel_examples.py) emits one JSON record for all 15 polynomial and matrix operations with inputs, expected values, observed values and independent verdicts.


## Rectangular and singular systems

`math.matrix.solve_general` accepts one rational right-hand-side column. It classifies the mathematical solution set even when the equations contradict each other. An `INCONSISTENT` result can therefore have successful execution and a passing mathematical check. Shape or encoding errors are rejected. An exact output coefficient whose reduced numerator or denominator exceeds 128 digits raises `OUTPUT_LIMIT_EXCEEDED`.

| Classification | Meaning and result |
| --- | --- |
| `UNIQUE` | The system is consistent and every column pivots. `particular` is its unique n×1 solution. |
| `AFFINE` | The system has free variables. Its solutions are the particular column plus an arbitrary rational linear combination of the returned basis columns. |
| `INCONSISTENT` | The augmented rank is greater than the coefficient rank. `particular` is null and the two lists are empty. |

In an affine result, `free_columns` enumerates free variables from left to right using zero-based indices. The particular solution sets those coordinates to zero. The corresponding rows of `nullspace_basis` form the identity, so the coefficient of each basis vector equals the associated free variable. A unique result has empty free-column and basis lists.

The producer uses exact row reduction. The verifier determines ranks using nonzero minors of A and the augmented matrix, verifies the free columns by prefix ranks, and checks every entry of Ax=b and each homogeneous basis equation. The 4×4 input limit bounds this independent minor enumeration. The results concern exact dimensionless rational equations.

For example, x + 2y = 3 and y + z = 1 have the full solution (x,y,z) = (1,1,0) + t(2,−1,1), for every rational t. The direct and local example runners both exercise this system.

### Locked SymPy reference comparison

Run `python tools/run_symbolic_trial.py` with the pinned CPython 3.14.10 runtime. The optional trial installs the reviewed, hash-locked SymPy 1.14.0 and mpmath 1.3.0 wheels in a temporary environment. After the 11 original checks and four calculus cases, it emits a separate `ASC-MATRIX-GENERAL-REFERENCE-001` JSON record.

The matrix comparison checks 128 exact rational systems across all 16 supported shapes. For each shape, four coefficient matrices are paired with a constructed consistent right-hand side and one with its final entry shifted by 3/7. SymPy independently computes both ranks and the solution set with `linsolve`. Substituting zero for its free parameters gives the particular vector. Differentiating its affine expressions with respect to each parameter gives the corresponding basis vector. The trial compares the entire typed result, runs the ASC verifier and exits unsuccessfully on any mismatch.

The fixed cases yield 25 unique, 60 affine and 43 inconsistent systems. The SHA-256 digest is `1398d68bebceb8756c5c41b274a6269a0d72b9222fb9e80a2993e3df81cb96e3` over newline-delimited canonical JSON arrays containing each fixture name, both typed inputs and its complete result. SymPy remains a trial-only dependency.

## Inconsistency certificate in revision 2

Select revision `"2"` of `math.matrix.solve_general` to obtain a constructive proof when a system has no solution. The result adds one required field, `inconsistency_witness`. It is null for `UNIQUE` and `AFFINE`. For `INCONSISTENT`, it contains an m×1 column vector of reduced rationals, one weight for each original equation. The weights satisfy

\[
y^\mathsf{T}A = 0, \qquad y^\mathsf{T}b = 1.
\]

If a solution existed, multiplying its equations by these weights and summing would give zero on the left and one on the right. For example, the equations `x = 1` and `2x = 3` produce the weights `[-2, 1]`.

```python
from asc.dev_matrix import compute_matrix, verify_matrix

def column(values):
    return {"type": "matrix", "rows": len(values), "columns": 1,
            "values": [[{"type": "integer", "value": str(v)}] for v in values]}

a, b = column([1, 2]), column([1, 3])
result = compute_matrix("solve_general", a, b, revision="2")
assert result["classification"] == "INCONSISTENT"
assert verify_matrix("solve_general", a, b, result, revision="2")
```

The producer applies the same row operations to A, b and the m×m identity. It selects the first reduced row with zero coefficient entries and nonzero right-hand side c, then divides that row’s identity-block entries by c. The verifier recomputes both ranks by minors and evaluates the certificate against the original equations by direct dot products. Several normalized witnesses may exist. Each passes verification if it satisfies both identities and the output bounds.

The augmented working array has at most four rows and nine columns. Each reduced witness component has the same 128-digit numerator and denominator limit as other rational output. If the selected witness exceeds this bound, execution returns `OUTPUT_LIMIT_EXCEEDED` and no partial result. The default revision `"1"` retains its original seven-field solution schema and independent rank proof.
