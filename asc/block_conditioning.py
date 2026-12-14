"""Exact two-coordinate conditioning for trusted dimensionless research data.

Inputs are plain ASC-BLOCK-REQUEST-1 objects. Wire framing, authorization,
event construction and restoration belong to separate interfaces. See the
R43 resource proof for the bounds on these specific integer expressions.
"""

from itertools import permutations
import json
import math
import re


_D = 1 << 1074
_BITS = 65_536
_WORK = 16_384
_DIAGNOSTIC_BYTES = 262_144
_REP = "UNREPRESENTABLE"


class BlockRefusal(ValueError):
    """Expected domain, resource or representability failure by guard code."""


def _require(ok, code):
    if not ok:
        raise BlockRefusal(code)


class _Meter:
    """Per-call integer results, including unreduced products and sums."""

    def __init__(self):
        self.work = 0
        self.max_bits = 0
        self(_D)

    def __call__(self, value):
        self.work += 1
        self.max_bits = max(self.max_bits, value.bit_length())
        _require(self.work <= _WORK and self.max_bits <= _BITS, "RESOURCE")
        return value

    def stats(self):
        return {"work": self.work, "max_bits": self.max_bits}

    def finish(self, **record):
        record["meter"] = self.stats()
        data = json.dumps(record, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True, allow_nan=False).encode("ascii")
        _require(len(data) <= _DIAGNOSTIC_BYTES, "RESOURCE")
        return record


def _pair(m, numerator, denominator):
    """Diagnostic rational only. The solver retains common denominators."""
    common = m(math.gcd(numerator, denominator))
    return [hex(m(numerator // common)), hex(m(denominator // common))]


def _integer(m, word):
    """Decode in units of 2^-1074 without passing through host floating point."""
    _require(type(word) is str and re.fullmatch("[0-9a-f]{16}", word), "WORD")
    raw = m(int(word, 16))
    exponent = (raw >> 52) & 2047
    _require(exponent != 2047, "NONFINITE")
    magnitude = raw & ((1 << 52) - 1)
    if exponent:
        magnitude = m(((1 << 52) + magnitude) << (exponent - 1))
    return -magnitude if raw >> 63 else magnitude


def _word(m, numerator, denominator):
    """Round the exact ratio to nearest, ties to even, refusing disappearance."""
    if not numerator:
        return "0000000000000000"
    scaled = m(abs(numerator) * _D)
    shift = max(0, m(scaled // denominator).bit_length() - 53)
    _require(shift <= 2045, _REP)
    spacing = m(denominator << shift)
    quotient, remainder = divmod(scaled, spacing)
    m(quotient)
    twice = m(2 * m(remainder))
    if twice > spacing or (twice == spacing and quotient & 1):
        quotient = m(quotient + 1)
    payload = m(quotient + (shift << 52))
    _require(0 < payload < 0x7ff0000000000000, _REP)
    return f"{payload | ((numerator < 0) << 63):016x}"


def _map(matrix, function):
    return [[function(x) for x in row] for row in matrix]


def _fields(record, names):
    _require(type(record) is dict and record.keys() == names, "SCHEMA")


def _inputs(m, request):
    _fields(request, {"schema", "parent", "observations"})
    _require(request["schema"] == "ASC-BLOCK-REQUEST-1", "SCHEMA")
    parent, observations = request["parent"], request["observations"]
    _fields(parent, {"coordinates", "units", "family", "df", "location", "scatter"})
    names, nu = parent["coordinates"], parent["df"]
    _require(type(names) is list and len(names) in (3, 4), "DIMENSION")
    n = len(names)
    _require(all(type(x) is str and re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,31}", x)
                 for x in names) and len(set(names)) == n, "COORDINATES")
    _require(parent["units"] == "1", "UNITS")
    _require(parent["family"] in ("GAUSSIAN", "STUDENT_T"), "FAMILY")
    _require(nu is None if parent["family"] == "GAUSSIAN" else
             type(nu) is int and 1 <= nu <= 998, "DF")
    location, matrix = parent["location"], parent["scatter"]
    _require(type(matrix) is list and len(matrix) == n and
             all(type(row) is list and len(row) == n for row in [location, *matrix]), "SHAPE")
    _require(type(observations) is list and len(observations) == 2, "OBSERVATION_COUNT")
    for item in observations:
        _fields(item, {"coordinate", "value"})
        _require(type(item["coordinate"]) is str, "OBSERVATION_UNKNOWN")
    keys = [item["coordinate"] for item in observations]
    _require(keys[0] != keys[1], "OBSERVATION_DUPLICATE")
    _require(all(key in names for key in keys), "OBSERVATION_UNKNOWN")
    indices = [names.index(key) for key in keys]
    mu = [_integer(m, x) for x in location]
    scatter = _map(matrix, lambda x: _integer(m, x))
    values = [_integer(m, item["value"]) for item in observations]
    _require(all(scatter[i][j] == scatter[j][i] for i in range(n)
                 for j in range(i)), "SYMMETRY")
    return names, mu, scatter, nu, indices, values


def validate_request(request):
    """Check decoded C0 structure, parameters, words and numeric symmetry."""
    _inputs(_Meter(), request)


def _positive(m, matrix, code):
    """Sylvester criterion on a symmetric integer matrix, order at most four."""
    for order in range(1, len(matrix) + 1):
        determinant = 0
        for p in permutations(range(order)):
            inversions = sum(p[i] > p[j] for j in range(order) for i in range(j))
            term = -1 if inversions % 2 else 1
            for i, j in enumerate(p):
                term = m(term * matrix[i][j])
            determinant = m(determinant + term)
        _require(determinant > 0, code)


def _checked_inputs(m, request):
    data = _inputs(m, request)
    matrix, (i, j) = data[2], data[4]
    u, v, w = matrix[i][i], matrix[i][j], matrix[j][j]
    det = m(m(u * w) - m(v * v))
    _require(u > 0 and det > 0, "OBSERVED_PD")
    _positive(m, matrix, "PARENT_PD")
    return data, (u, v, w, det)


def _check_words(m, words):
    _positive(m, _map(words, lambda x: _integer(m, x)), _REP)


def _stored_covariance(m, words, df):
    """Apply the rounded factor to stored scatter, including signed zeros."""
    if df in (1, 2):
        return None
    factor = _D if df is None else _integer(m, _word(m, df, df - 2))
    denominator = m(_D * _D)

    def product(word):
        x = _integer(m, word)
        return _word(m, m(x * factor), denominator) if x else word

    covariance = _map(words, product)
    _check_words(m, covariance)
    return covariance


class _Targets:
    """Location and matrix numerators sharing one denominator per field."""

    def __init__(self, m, names, df, means, mean_den, schur, schur_den, scale):
        self.names, self.df = names, df
        self.means, self.mean_den = means, mean_den
        self.schur, self.schur_den = schur, schur_den
        self.scatter = _map(schur, lambda x: m(x * scale[0]))
        self.scatter_den = m(schur_den * scale[1])

    def covariance(self, m, convert):
        if self.df in (1, 2):
            return None
        factor, divisor = (1, 1) if self.df is None else (self.df, self.df - 2)
        den = m(self.scatter_den * divisor)
        return _map(self.scatter, lambda x: convert(m, m(x * factor), den))

    def exact(self, m):
        return dict(coordinates=self.names.copy(), df=self.df,
                    location=[_pair(m, x, self.mean_den) for x in self.means],
                    schur=_map(self.schur, lambda x: _pair(m, x, self.schur_den)),
                    scatter=_map(self.scatter, lambda x: _pair(m, x, self.scatter_den)),
                    covariance=self.covariance(m, _pair))

    def stored(self, m):
        location = [_word(m, x, self.mean_den) for x in self.means]
        schur = _map(self.schur, lambda x: _word(m, x, self.schur_den))
        scatter = _map(self.scatter, lambda x: _word(m, x, self.scatter_den))
        _check_words(m, schur)
        _check_words(m, scatter)
        return dict(coordinates=self.names.copy(), df=self.df, location=location,
                    schur=schur, scatter=scatter,
                    covariance=_stored_covariance(m, scatter, self.df))


def _dot(m, a, b):
    return m(m(a[0] * b[0]) + m(a[1] * b[1]))


def _solve(m, block, rhs):
    """Symmetric elimination, then exact back-substitution in determinant units."""
    u, v, _, det = block
    second = m(m(u * rhs[1]) - m(v * rhs[0]))
    dividend = m(m(det * rhs[0]) - m(v * second))
    first, rem = divmod(dividend, u)
    if m(rem):
        raise ArithmeticError("Nonintegral back-substitution")
    return m(first), second


def _diagnostics(m, block, targets, solutions):
    u, v, w, det = block
    rows = ((u, v), (v, w))
    size = m(max(u, w) + abs(v))
    residuals = []
    for rhs, y in zip(targets, solutions, strict=True):
        def norm(vector, multiplier):
            return max(abs(m(_dot(m, row, vector) - m(f * multiplier)))
                       for row, f in zip(rows, rhs, strict=True))

        if norm(y, det):
            raise ArithmeticError("Nonzero exact solve residual")
        try:
            q = [_integer(m, _word(m, x, det)) for x in y]
        except BlockRefusal as exc:
            if str(exc) != _REP:
                raise
            rounded = "UNRESOLVED"
        else:
            scale = m(m(size * max(map(abs, q))) + m(_D * max(map(abs, rhs))))
            rounded = _pair(m, norm(q, _D), scale or 1)
        residuals.append(dict(exact=_pair(m, 0, 1), rounded=rounded))
    return _pair(m, m(size * size), det), residuals


def _direct(m, request):
    (names, mu, matrix, nu, observed, values), block = _checked_inputs(m, request)
    _stored_covariance(m, request["parent"]["scatter"], nu)
    keep = [i for i in range(len(names)) if i not in observed]
    shift = [m(x - mu[j]) for x, j in zip(values, observed, strict=True)]
    cross = [[matrix[i][j] for j in observed] for i in keep]
    rhs = [shift, *cross]
    solved = [_solve(m, block, f) for f in rhs]
    condition, residuals = _diagnostics(m, block, rhs, solved)
    det = block[3]
    den = m(_D * det)
    delta = _dot(m, shift, solved[0])
    if delta < 0:
        raise ArithmeticError("Negative innovation quadratic form")
    means = [m(m(mu[i] * det) + _dot(m, row, solved[0]))
             for i, row in zip(keep, cross, strict=True)]
    schur = [[m(m(matrix[i][j] * det) - _dot(m, row, solved[k + 1]))
              for k, j in enumerate(keep)] for i, row in zip(keep, cross, strict=True)]
    df = None if nu is None else nu + 2
    scale = (1, 1) if nu is None else (m(m(nu * den) + delta), m(df * den))
    law = _Targets(m, [names[i] for i in keep], df, means, den, schur, den, scale)
    direct = dict(words=law.stored(m), exact=law.exact(m), delta=_pair(m, delta, den),
                  solves=_map(zip(*solved, strict=True), lambda x: _pair(m, x, det)),
                  exact_covariance_one_round=law.covariance(m, _word))
    return m.finish(direct=direct, condition_inf=condition, residuals=residuals)


def condition_block(request):
    """Return a direct terminal words result and exact diagnostics, or BlockRefusal.

    Only 3-D/4-D synthetic Gaussian and Student laws with two named
    observations are supported. All work is local to this call. The input
    remains unchanged. No inference about source identity or authorization.
    """
    m = _Meter()
    try:
        return _direct(m, request)
    except BlockRefusal as exc:
        exc.meter = m.stats()
        raise
