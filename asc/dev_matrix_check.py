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


def check_result(operation, left, right, value):
    """Verify a previously shape-validated input and decoded candidate."""
    m, n = len(left), len(left[0])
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
