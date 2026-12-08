"""Bounded exact rational matrices for development, operation revision 1."""
from fractions import Fraction

from .contracts import ContractError, MAX_DIGITS, fields, require
from .dev_arithmetic import OutputLimitError
from .dev_matrix_check import check_result
from .evidence import exact_fraction


MAX_DIMENSION = 4
_COMPONENT_LIMIT = 10 ** MAX_DIGITS
_UNARY = ("transpose", "determinant", "rank", "inverse")
_BINARY = ("add", "subtract", "multiply", "solve", "solve_general")


def _matrix(value, *, output=False):
    """Check explicit nonempty shape before decoding entries as Fractions."""
    fields(value, {"type", "rows", "columns", "values"})
    require(value["type"] == "matrix", "Expected a matrix")
    m, n = value["rows"], value["columns"]
    require(all(type(d) is int and 1 <= d <= MAX_DIMENSION for d in (m, n)),
            "Matrix dimensions must be integers from 1 to 4")
    rows = value["values"]
    require(type(rows) is list and len(rows) == m, "Matrix row count mismatch")
    data = []
    for row in rows:
        require(type(row) is list and len(row) == n, "Matrix column count mismatch")
        data.append([exact_fraction(cell) for cell in row])
        if output:
            require(all(cell["type"] == "rational" for cell in row), "Expected rational output cells")
    return data


def _operands(operation, a, b):
    require(type(operation) is str and operation in _UNARY + _BINARY, "Unknown matrix operation")
    left = _matrix(a)
    m, n = len(left), len(left[0])
    if operation in ("determinant", "inverse", "solve"):
        require(m == n, "Operation requires a square matrix")
    if operation in _UNARY:
        require(b is None, "Unexpected second matrix")
        return left, None
    right = _matrix(b)
    if operation == "solve_general":
        require(len(right) == m and len(right[0]) == 1, "General solve requires one right-hand side for each row")
    elif operation in ("add", "subtract"):
        require((len(right), len(right[0])) == (m, n), "Addition and subtraction require equal shapes")
    else:
        require(len(right) == n, "Matrix inner dimensions must agree")
    return left, right


def _rational(value):
    if abs(value.numerator) >= _COMPONENT_LIMIT or value.denominator >= _COMPONENT_LIMIT:
        raise OutputLimitError(OutputLimitError.code)
    return {"type": "rational", "numerator": str(value.numerator), "denominator": str(value.denominator)}


def _encode(rows):
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[_rational(cell) for cell in row] for row in rows]}


def _identity(n):
    return [[Fraction(int(i == j)) for j in range(n)] for i in range(n)]


def _eliminate(left, rhs):
    """Gauss-Jordan reduction with exact row swaps, pivot product and RHS updates."""
    rows = [row[:] for row in left] if rhs is None else [a + b for a, b in zip(left, rhs)]
    m, n = len(left), len(left[0])
    pivots = []
    determinant = Fraction(1)
    for col in range(n):
        rank = len(pivots)
        pivot_row = next((i for i in range(rank, m) if rows[i][col]), None)
        if pivot_row is None:
            continue
        if pivot_row != rank:
            rows[rank], rows[pivot_row] = rows[pivot_row], rows[rank]
            determinant = -determinant
        pivot = rows[rank][col]
        determinant *= pivot
        rows[rank] = [cell / pivot for cell in rows[rank]]
        for i in range(m):
            factor = rows[i][col]
            if i != rank and factor:
                rows[i] = [v - factor * p for v, p in zip(rows[i], rows[rank])]
        pivots.append(col)
        if len(pivots) == m:
            break
    return rows, pivots, determinant if len(pivots) == n else Fraction(0)


def _solve_general(reduced, pivots, n):
    """Describe every solution using the free variables of the reduced system."""
    rank = len(pivots)
    result = {"type": "linear_solution", "classification": "INCONSISTENT",
              "rank": rank, "augmented_rank": rank, "free_columns": [],
              "particular": None, "nullspace_basis": []}
    # Remaining coefficient rows are zero. One nonzero RHS adds one to rank.
    if any(row[n] for row in reduced[rank:]):
        result["augmented_rank"] = rank + 1
        return result
    free = [j for j in range(n) if j not in pivots]
    particular = [[Fraction(0)] for _ in range(n)]
    for i, pivot in enumerate(pivots):
        particular[pivot][0] = reduced[i][n]
    basis = []
    for j in free:
        vector = [[Fraction(int(k == j))] for k in range(n)]
        for i, pivot in enumerate(pivots):
            vector[pivot][0] = -reduced[i][j]
        basis.append(_encode(vector))
    result.update(classification="AFFINE" if free else "UNIQUE", free_columns=free,
                  particular=_encode(particular), nullspace_basis=basis)
    return result


def _decode_solution(value, n):
    """Bound wire input and decode only canonical rational column vectors."""
    fields(value, {"type", "classification", "rank", "augmented_rank", "free_columns",
                   "particular", "nullspace_basis"})
    require(value["type"] == "linear_solution", "Expected a linear solution")
    require(value["classification"] in ("UNIQUE", "AFFINE", "INCONSISTENT"), "Unknown solution classification")
    for key in ("rank", "augmented_rank"):
        require(type(value[key]) is int and 0 <= value[key] <= MAX_DIMENSION, "Invalid matrix rank")
    free = value["free_columns"]
    require(type(free) is list and len(free) <= n and all(type(j) is int and 0 <= j < n for j in free),
            "Invalid free columns")
    basis = value["nullspace_basis"]
    require(type(basis) is list and len(basis) == len(free), "Invalid nullspace basis length")

    def column(wire):
        matrix = _matrix(wire, output=True)
        require(len(matrix) == n and len(matrix[0]) == 1, "Invalid solution vector shape")
        return matrix

    particular = None if value["particular"] is None else column(value["particular"])
    return dict(value, particular=particular, nullspace_basis=[column(v) for v in basis])


def compute_matrix(operation, a, b=None):
    """Compute a dimensionless exact scalar, matrix or general solution set.

    Accept explicit 1..4 shapes and canonical typed integer/rational cells.
    solve handles square invertible A and multiple RHS columns. solve_general
    classifies a rectangular A and one RHS column. Raise ContractError for a domain
    or shape failure and OutputLimitError for any oversized reduced result.
    """
    left, right = _operands(operation, a, b)
    if operation == "transpose":
        return _encode(list(zip(*left)))
    if operation in ("add", "subtract"):
        sign = 1 if operation == "add" else -1
        return _encode([[x + sign * y for x, y in zip(row_a, row_b)]
                        for row_a, row_b in zip(left, right)])
    if operation == "multiply":
        columns = list(zip(*right))
        return _encode([[sum(x * y for x, y in zip(row, column)) for column in columns]
                        for row in left])
    rhs = _identity(len(left)) if operation == "inverse" else right
    reduced, pivots, determinant = _eliminate(left, rhs)
    if operation == "solve_general":
        return _solve_general(reduced, pivots, len(left[0]))
    rank = len(pivots)
    if operation == "rank":
        return {"type": "integer", "value": str(rank)}
    if operation == "determinant":
        return _rational(determinant)
    require(rank == len(left), "Singular matrix has no unique solution")
    return _encode([row[len(left):] for row in reduced])


def verify_matrix(operation, a, b, output):
    """Return whether a typed candidate passes the independent bounded verifier.

    Malformed inputs, noncanonical outputs, singular solves and incorrect
    values return False. Producers and verifiers share wire validation only.
    """
    try:
        left, right = _operands(operation, a, b)
        if operation == "solve_general":
            value = _decode_solution(output, len(left[0]))
        elif operation in ("determinant", "rank"):
            value = exact_fraction(output)
            if output["type"] != ("integer" if operation == "rank" else "rational"):
                return False
        else:
            value = _matrix(output, output=True)
        return check_result(operation, left, right, value)
    except ContractError:
        return False
