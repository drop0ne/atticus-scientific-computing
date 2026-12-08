"""Fixed, dimensionless ASC reuse cases and independent standard-library calculations.

Only run_workflow invokes the supplied ASC adapter. reference computes a baseline
in the current process. expected contains hand-derived wire results. The affine
certificate uses the known row dependency, a nonzero minor, and free coordinates.
"""
from fractions import Fraction
from math import comb, gcd


POSITIVE_WORKFLOWS = ("polynomial_roundtrip", "affine_system", "scalar_chain")
NEGATIVE_WORKFLOWS = ("polynomial_degree_limit", "inconsistent_system", "scalar_zero_divisor")
REVISION_COMPARISONS = ("affine_system_v2", "inconsistent_system_v2", "definite_degree_32")
WORKFLOWS = POSITIVE_WORKFLOWS + NEGATIVE_WORKFLOWS + REVISION_COMPARISONS
REJECTIONS = {"polynomial_degree_limit": "OUTPUT_LIMIT_EXCEEDED", "scalar_zero_divisor": "INVALID_OPERATION"}

_POLYNOMIAL = ("7/3", "-2/5", "0", "5/4", "-3/7")  # ascending powers
_A = ((2, -1, 0, 3), (0, 0, 3, -2), (4, -2, 3, 4))
_B = (5, -1, 9)
_CONTRADICTION = (5, -1, 10)


def _rational(value):
    value = Fraction(value)
    return {"type": "rational", "numerator": str(value.numerator), "denominator": str(value.denominator)}


def _integer(value):
    return {"type": "integer", "value": str(value)}


def _poly(coefficients):
    return {"type": "polynomial", "coefficients": [_rational(v) for v in coefficients]}


def _matrix(rows):
    return {"type": "matrix", "rows": len(rows), "columns": len(rows[0]),
            "values": [[_rational(v) for v in row] for row in rows]}


def _column(vector):
    return _matrix([(v,) for v in vector])


def _solution(affine, particular=None, basis=(), *, rank=2, augmented_rank=None):
    if augmented_rank is None:
        augmented_rank = 2 if affine else 3
    return {"type": "linear_solution", "classification": "AFFINE" if affine else "INCONSISTENT",
            "rank": rank, "augmented_rank": augmented_rank, "free_columns": [1, 3] if affine else [],
            "particular": _column(particular) if affine else None, "nullspace_basis": [_column(v) for v in basis]}


def _intermediate(value):
    if value is None:
        raise ValueError("Required intermediate result is unavailable")
    return value


def run_workflow(name, call):
    """Invoke fixed ASC capabilities. Feed their actual returned values into dependent steps."""
    if name == "polynomial_roundtrip":
        slope = call("math.polynomial.differentiate", {"a": _poly(_POLYNOMIAL)})
        return call("math.polynomial.integrate", {"a": _intermediate(slope)})
    if name in ("affine_system", "inconsistent_system", "affine_system_v2", "inconsistent_system_v2"):
        rhs = _B if name.startswith("affine_system") else _CONTRADICTION
        revision = "2" if name.endswith("_v2") else "1"
        return call("math.matrix.solve_general", {"a": _matrix(_A), "b": _column(rhs)}, revision)
    if name == "definite_degree_32":
        return call("math.polynomial.integrate_definite",
                    {"a": _poly((0,) * 32 + (1,)), "lower": _integer(0), "upper": _integer(1)})
    if name == "scalar_chain":
        divisor = call("math.integer.gcd", {"a": _integer(-84), "b": _integer(30)})
        product = call("math.rational.multiply", {"a": _intermediate(divisor), "b": _rational("-7/15")})
        total = call("math.rational.add", {"a": _intermediate(product), "b": _rational("11/6")})
        return call("math.rational.divide", {"a": _intermediate(total), "b": _rational("-29/14")})
    if name == "polynomial_degree_limit":
        return call("math.polynomial.integrate", {"a": _poly((0,) * 32 + (1,))})
    if name == "scalar_zero_divisor":
        zero = call("math.rational.add", {"a": _rational("-5/7"), "b": _rational("5/7")})
        return call("math.rational.divide", {"a": _rational(1), "b": _intermediate(zero)})
    raise ValueError("Unknown research reuse workflow")


def expected(name):
    """Return a fresh exact answer transcribed from the synthetic case's analytic solution."""
    if name == "polynomial_roundtrip":
        return _poly((0, "-2/5", 0, "5/4", "-3/7"))
    if name == "affine_system":
        return _solution(True, ("5/2", 0, "-1/3", 0), (("1/2", 1, 0, 0), ("-3/2", 0, "2/3", 1)))
    if name == "inconsistent_system":
        return _solution(False)
    if name == "affine_system_v2":
        return dict(expected("affine_system"), inconsistency_witness=None)
    if name == "inconsistent_system_v2":
        return dict(_solution(False), inconsistency_witness=_column((-2, -1, 1)))
    if name == "definite_degree_32":
        return _rational("1/33")
    if name == "scalar_chain":
        return _rational("7/15")
    if name in REJECTIONS:
        return None
    raise ValueError("Unknown research reuse workflow")


def _row_rank(rows):
    pivots = {}
    for row in rows:
        values = [Fraction(v) for v in row]
        for j, v in enumerate(values):
            if not v:
                continue
            if j not in pivots:
                pivots[j] = [x/v for x in values]
                break
            for k in range(j, len(values)):
                values[k] -= v * pivots[j][k]
    return len(pivots)


def _reference_system(rhs):
    rank = _row_rank(_A)
    augmented = _row_rank([row + (v,) for row, v in zip(_A, rhs)])
    if augmented > rank:
        return _solution(False, rank=rank, augmented_rank=augmented)
    # Columns 0 and 2 form a nonsingular two-by-two minor. Resolve these
    # coordinates by Cramer's rule for three assignments of the two parameters.
    def point(s, t):
        a, b, c, d = _A[0][0], _A[0][2], _A[1][0], _A[1][2]
        y, z = [rhs[i] - _A[i][1] * s - _A[i][3] * t for i in (0, 1)]
        determinant = a*d - c*b
        return (Fraction(d*y-b*z, determinant), s, Fraction(a*z-c*y, determinant), t)

    base = point(0, 0)
    basis = [tuple(x-y for x, y in zip(v, base)) for v in (point(1, 0), point(0, 1))]
    return _solution(True, base, basis, rank=rank, augmented_rank=augmented)


def reference(name):
    """Compute the same fixed tasks in-process using fractions, gcd and Cramer's rule."""
    if name in ("affine_system", "inconsistent_system"):
        return _reference_system(_B if name == "affine_system" else _CONTRADICTION)
    if name == "affine_system_v2":
        return dict(_reference_system(_B), inconsistency_witness=None)
    if name == "inconsistent_system_v2":
        # The cross product of two independent columns is a left-null vector.
        u, v = (tuple(row[j] for row in _A) for j in (0, 2))
        normal = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
        scale = sum(value * b for value, b in zip(normal, _CONTRADICTION))
        return dict(_reference_system(_CONTRADICTION),
                    inconsistency_witness=_column(Fraction(n, scale) for n in normal))
    if name == "definite_degree_32":
        # Substitute t=1-x and integrate the 33 terms of (1-t)^32 exactly.
        return _rational(sum(Fraction((-1)**k * comb(32, k), k+1) for k in range(33)))
    if name == "polynomial_roundtrip":
        slope = [i * Fraction(c) for i, c in enumerate(_POLYNOMIAL) if i]
        return _poly([0] + [c/i for i, c in enumerate(slope, start=1)])
    if name == "polynomial_degree_limit":
        primitive = [Fraction(0)] * 33 + [Fraction(1, 33)]
        return _poly(primitive) if len(primitive) - 1 <= 32 else None
    if name == "scalar_chain":
        product = gcd(-84, 30) * Fraction(-7, 15)
        return _rational((product + Fraction(11, 6)) / Fraction(-29, 14))
    if name == "scalar_zero_divisor":
        try:
            return _rational(Fraction(1) / (Fraction(-5, 7) + Fraction(5, 7)))
        except ZeroDivisionError:
            return None
    raise ValueError("Unknown research reuse workflow")


def _decode_rational(wire):
    if type(wire) is not dict or set(wire) != {"type", "numerator", "denominator"} or wire["type"] != "rational":
        raise ValueError("Invalid rational")
    n, d = wire["numerator"], wire["denominator"]
    if type(n) is not str or type(d) is not str or not 1 <= len(n.removeprefix("-")) <= 128 or not 1 <= len(d) <= 128:
        raise ValueError("Invalid rational components")
    value = Fraction(int(n), int(d))
    if wire != _rational(value):
        raise ValueError("Noncanonical rational")
    return value


def _decode_column(wire, rows=4):
    if (type(wire) is not dict or set(wire) != {"type", "rows", "columns", "values"} or wire["type"] != "matrix"
            or type(wire["columns"]) is not int or wire["columns"] != 1
            or type(wire["rows"]) is not int or wire["rows"] != rows
            or type(wire["values"]) is not list or len(wire["values"]) != rows
            or not all(type(row) is list and len(row) == 1 for row in wire["values"])):
        raise ValueError("Expected a rational column of the specified size")
    return tuple(_decode_rational(row[0]) for row in wire["values"])


def _verify_system(rhs, output):
    # A nonzero minor gives rank >= 2; row3 = 2*row1 + row2 gives rank <= 2.
    minor = _A[0][0]*_A[1][2] - _A[1][0]*_A[0][2]
    if not minor or any(c != 2*a+b for a, b, c in zip(*_A)):
        return False
    consistent = rhs[2] == 2*rhs[0] + rhs[1]
    if (type(output) is not dict or set(output) != set(_solution(False)) or output["type"] != "linear_solution"
            or type(output["rank"]) is not int or output["rank"] != 2
            or type(output["augmented_rank"]) is not int or output["augmented_rank"] != (2 if consistent else 3)):
        return False
    if not consistent:
        return output == _solution(False)
    free = output["free_columns"]
    if (output["classification"] != "AFFINE" or type(free) is not list
            or any(type(j) is not int for j in free) or free != [1, 3]
            or type(output["nullspace_basis"]) is not list or len(output["nullspace_basis"]) != 2):
        return False
    base = _decode_column(output["particular"])
    vectors = [_decode_column(v) for v in output["nullspace_basis"]]
    # Identity on the two free coordinates proves independence. Rank-nullity
    # then makes these two kernel vectors a basis of the full kernel.
    for x, coordinates, target in zip([base] + vectors, ((0, 0), (1, 0), (0, 1)), (rhs, (0, 0, 0), (0, 0, 0))):
        if (x[1], x[3]) != coordinates or tuple(sum(a*v for a, v in zip(row, x)) for row in _A) != target:
            return False
    return True


def verify_workflow(name, output):
    """Check the canonical final value independently. A null requires separate API error evidence."""
    if name not in WORKFLOWS:
        raise ValueError("Unknown research reuse workflow")
    try:
        if name in REJECTIONS:
            return output is None
        if name in ("affine_system", "inconsistent_system"):
            return _verify_system(_B if name == "affine_system" else _CONTRADICTION, output)
        if name in ("affine_system_v2", "inconsistent_system_v2"):
            if type(output) is not dict:
                return False
            result = output.copy()
            witness = result.pop("inconsistency_witness")
            if name == "affine_system_v2":
                return witness is None and _verify_system(_B, result)
            y = _decode_column(witness, rows=len(_A))
            return (_verify_system(_CONTRADICTION, result)
                    and all(sum(a*v for a, v in zip(column, y)) == 0 for column in zip(*_A))
                    and sum(b*v for b, v in zip(_CONTRADICTION, y)) == 1)
        if name == "definite_degree_32":
            return 33 * _decode_rational(output) == 1
        if name == "scalar_chain":
            return 15 * _decode_rational(output) == 7
        # P(x) - P(0) is the unique normalized primitive of P'. Five
        # distinct point values establish equality under this degree-four bound.
        if (type(output) is not dict or set(output) != {"type", "coefficients"} or output["type"] != "polynomial"
                or type(output["coefficients"]) is not list or len(output["coefficients"]) != 5):
            return False
        coeff = [_decode_rational(c) for c in output["coefficients"]]
        p = [Fraction(c) for c in _POLYNOMIAL]
        return coeff[0] == 0 and all(sum(c*x**i for i, c in enumerate(coeff)) ==
                                     sum(c*x**i for i, c in enumerate(p)) - p[0] for x in (-2, -1, 0, 1, 2))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return False
