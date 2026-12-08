"""Independent bounded certificates for dimensionless exact matrix operations."""
from itertools import combinations, permutations
from math import prod


def _minor(matrix, rows, columns):
    """Leibniz determinant for one selected minor (at most 4! products)."""
    total = 0
    for order in permutations(range(len(rows))):
        swaps = sum(a > b for i, a in enumerate(order) for b in order[i + 1:])
        term = prod(matrix[r][columns[order[i]]] for i, r in enumerate(rows))
        total += -term if swaps % 2 else term
    return total


def _rank(matrix):
    """The greatest order of any nonzero minor is the rank over the rationals."""
    m, n = len(matrix), len(matrix[0])
    for size in range(min(m, n), 0, -1):
        for rows in combinations(range(m), size):
            for cols in combinations(range(n), size):
                if _minor(matrix, rows, cols):
                    return size
    return 0


def _product_equals(a, b, target):
    """Compare each result column to a linear combination of columns of A."""
    for j in range(len(b[0])):
        combined = [0] * len(a)
        for k, row in enumerate(b):
            for i in range(len(a)):
                combined[i] += a[i][k] * row[j]
        if any(v != target[i][j] for i, v in enumerate(combined)):
            return False
    return True


def _check_solution(left, right, result):
    """Use exact minors, residuals and free-coordinate normalization to prove the set."""
    rank = _rank(left)
    augmented_rank = _rank([a + b for a, b in zip(left, right)])
    if result["rank"] != rank or result["augmented_rank"] != augmented_rank:
        return False
    free, particular, basis = result["free_columns"], result["particular"], result["nullspace_basis"]
    if augmented_rank > rank:
        if result["classification"] != "INCONSISTENT" or particular is not None or free or basis:
            return False
        if "inconsistency_witness" in result:
            y = result["inconsistency_witness"]
            if y is None:
                return False
            weights = [row[0] for row in y]
            # Check the original equations by direct dot products, independently
            # of the producer's pivots, row operations and choice of certificate.
            for col in zip(*left):
                if sum(w * a for w, a in zip(weights, col)):
                    return False
            return sum(w * row[0] for w, row in zip(weights, right)) == 1
        return True

    if result.get("inconsistency_witness") is not None:
        return False
    n = len(left[0])
    if result["classification"] != ("UNIQUE" if rank == n else "AFFINE") or particular is None:
        return False
    if len(free) != n - rank or not _product_equals(left, particular, right):
        return False
    # A column is free exactly when appending it leaves the prefix rank unchanged.
    previous = 0
    canonical_free = []
    for j in range(n):
        prefix_rank = rank if j == n - 1 else _rank([row[:j + 1] for row in left])
        if prefix_rank == previous:
            canonical_free.append(j)
        previous = prefix_rank
    if free != canonical_free or any(particular[j][0] != 0 for j in free):
        return False
    zero = [[0] for _ in left]
    for index, vector in enumerate(basis):
        if any(vector[j][0] != int(index == k) for k, j in enumerate(free)):
            return False
        if not _product_equals(left, vector, zero):
            return False
    return True


def check_result(operation, left, right, value):
    """Verify a previously shape-validated input and decoded candidate."""
    m, n = len(left), len(left[0])
    if operation == "solve_general":
        return _check_solution(left, right, value)
    if operation == "rank":
        return value == _rank(left)
    if operation == "determinant":
        return value == _minor(left, range(m), range(n))

    width = len(right[0]) if right is not None else n
    shape = (n, m) if operation == "transpose" else (m, width)
    if (len(value), len(value[0])) != shape:
        return False
    if operation == "transpose":
        return all(value[j][i] == left[i][j] for i in range(m) for j in range(n))
    if operation == "add":
        return all(v - y == x for rv, ry, rx in zip(value, right, left) for v, y, x in zip(rv, ry, rx))
    if operation == "subtract":
        return all(v + y == x for rv, ry, rx in zip(value, right, left) for v, y, x in zip(rv, ry, rx))
    if operation == "multiply":
        return _product_equals(left, right, value)
    if operation == "inverse":
        identity = [[int(i == j) for j in range(n)] for i in range(n)]
        return _product_equals(left, value, identity) and _product_equals(value, left, identity)
    # A residual of zero proves the unique solution only when A is nonsingular.
    return bool(_minor(left, range(n), range(n))) and _product_equals(left, value, right)
