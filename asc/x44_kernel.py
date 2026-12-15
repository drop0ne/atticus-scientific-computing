"""Fraction-free simultaneous conditioning for trusted, dimensionless inputs.

Independent version X44 admits only 7/3, 7/4 and 8/4 under X44 requests.
Original request tags retain the original domains. All routes are isolated
development proposals. Use asc.x44_event with detached authority.
See research/x44/CONTRACT.md for resource and registration constraints.
"""
import json
import math
import re


SIZES = {5: (2, 3), 6: (2, 3)}
EXTENDED = {7: (3, 4), 8: (4,)}
_D = 1 << 1074
_BITS = 65_536
_WORK = 65_536
_DIAGNOSTIC_BYTES = 524_288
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
        self.exact_divisions = self.positive_pivots = 0
        self.max_bits = 0
        self(_D)

    def __call__(self, value):
        self.work += 1
        self.max_bits = max(self.max_bits, value.bit_length())
        _require(self.work <= _WORK and self.max_bits <= _BITS, "RESOURCE")
        return value

    def stats(self):
        return dict(work=self.work, max_bits=self.max_bits,
                    exact_divisions=self.exact_divisions, positive_pivots=self.positive_pivots)

    def finish(self, **record):
        record["schema"] = "ASC-LARGE-DIAGNOSTIC-1"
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
    _require(request["schema"] in ("ASC-BLOCK-REQUEST-1", "ASC-LARGE-REQUEST-1", "ASC-X44-REQUEST-1"), "SCHEMA")
    sizes = EXTENDED if request["schema"] == "ASC-X44-REQUEST-1" else SIZES
    overlap = request["schema"] == "ASC-BLOCK-REQUEST-1"
    parent, observations = request["parent"], request["observations"]
    _fields(parent, {"coordinates", "units", "family", "df", "location", "scatter"})
    names, nu = parent["coordinates"], parent["df"]
    _require(type(names) is list and len(names) in ((3, 4) if overlap else sizes), "DIMENSION")
    n = len(names)
    _require(all(type(x) is str and re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,31}", x)
                 for x in names) and len(set(names)) == n, "COORDINATES")
    _require(parent["units"] == "1", "UNITS")
    _require(parent["family"] in ("GAUSSIAN", "STUDENT_T"), "FAMILY")
    k = len(observations) if type(observations) is list else 0
    max_df = 1000 - (k if not overlap and 2 <= k <= 4 else 2)
    _require(nu is None if parent["family"] == "GAUSSIAN" else
             type(nu) is int and 1 <= nu <= max_df, "DF")
    location, matrix = parent["location"], parent["scatter"]
    _require(type(matrix) is list and len(matrix) == n and
             all(type(row) is list and len(row) == n for row in [location, *matrix]), "SHAPE")
    _require(k in ((2,) if overlap else sizes[n]) and 1 <= n-k <= 4, "OBSERVATION_COUNT")
    for item in observations:
        _fields(item, {"coordinate", "value"})
    # Structural checks span the whole list before any name association.
    _require(all(type(item["coordinate"]) is str for item in observations), "SCHEMA")
    _require(all(type(item["value"]) is str for item in observations), "WORD")
    keys = [item["coordinate"] for item in observations]
    _require(len(set(keys)) == k, "OBSERVATION_DUPLICATE")
    _require(all(key in names for key in keys), "OBSERVATION_UNKNOWN")
    indices = [names.index(key) for key in keys]
    mu = [_integer(m, x) for x in location]
    scatter = _map(matrix, lambda x: _integer(m, x))
    values = [_integer(m, item["value"]) for item in observations]
    _require(all(scatter[i][j] == scatter[j][i] for i in range(n)
                 for j in range(i)), "SYMMETRY")
    return names, mu, scatter, nu, indices, values


def validate_request(request):
    """Check decoded request structure, parameters, words and exact symmetry."""
    _inputs(_Meter(), request)


def _divide(m, num, den):
    q, r = divmod(num, den)
    if m(r):
        raise ArithmeticError("Nonzero fraction-free remainder")
    m.exact_divisions += 1
    return m(q)


def _triangular(m, matrix, code, columns=()):
    """Form upper augmented rows and determinant using positive leading minors.

    The preceding minor divides each new bordered determinant exactly.
    A nonpositive pivot rejects the matrix before it can become a divisor.
    """
    n = len(matrix)
    a = [row + [col[i] for col in columns] for i, row in enumerate(matrix)]
    prev = 1
    for i in range(n):
        pivot = a[i][i]
        _require(pivot > 0, code)
        m.positive_pivots += 1
        for j in range(i+1, n):
            for t in range(i+1, n+len(columns)):
                value = m(m(pivot*a[j][t]) - m(a[j][i]*a[i][t]))
                a[j][t] = _divide(m, value, prev)
            a[j][i] = 0
        prev = pivot
    return a, prev


def _positive(m, matrix, code):
    _triangular(m, matrix, code)


def _dot(m, left, right):
    val = 0
    for a, b in zip(left, right, strict=True):
        val = m(val + m(a*b))
    return val


def _substitute(m, block, augmented, det, columns):
    """Back solve in determinant units. Verify each exact original equation."""
    k = len(block)
    answers = []
    for t, rhs in enumerate(columns):
        x = [0]*k
        for i in range(k-1, -1, -1):
            r = m(augmented[i][k+t]*det)
            for j in range(i+1, k):
                r = m(r - m(augmented[i][j]*x[j]))
            x[i] = _divide(m, r, augmented[i][i])
        for row, val in zip(block, rhs, strict=True):
            if m(_dot(m, row, x) - m(val*det)):
                raise ArithmeticError("Residual")
        answers.append(x)
    return answers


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


def _diagnostics(m, block, targets, solutions):
    """R43 controls only. The adjugate norm formula here assumes two axes."""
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
    """Work on the 2**-1074 grid until all exact targets are known."""
    names, mu, matrix, nu, obs, values = _inputs(m, request)
    keep = [i for i in range(len(names)) if i not in obs]
    k = len(obs)
    shift = [m(x - mu[j]) for x, j in zip(values, obs, strict=True)]
    cross = [[matrix[i][j] for j in obs] for i in keep]
    block = [[matrix[i][j] for j in obs] for i in obs]
    rhs = [shift, *cross]
    augmented, det = _triangular(m, block, "OBSERVED_PD", rhs)
    _positive(m, matrix, "PARENT_PD")
    _stored_covariance(m, request["parent"]["scatter"], nu)
    solved = _substitute(m, block, augmented, det, rhs)
    den = m(_D * det)
    delta = _dot(m, shift, solved[0])
    if delta < 0:
        raise ArithmeticError("Negative innovation quadratic form")
    means = [m(m(mu[i]*det) + _dot(m, row, solved[0]))
             for i, row in zip(keep, cross, strict=True)]
    schur = [[m(m(matrix[i][j]*det) - _dot(m, row, solved[t+1]))
              for t, j in enumerate(keep)] for i, row in zip(keep, cross, strict=True)]
    if schur != list(map(list, zip(*schur, strict=True))):
        raise ArithmeticError("Asymmetric Schur")
    df = None if nu is None else nu+k
    scale = (1, 1) if nu is None else (m(m(nu*den) + delta), m(df*den))
    law = _Targets(m, [names[i] for i in keep], df, means, den, schur, den, scale)
    direct = dict(words=law.stored(m), exact=law.exact(m), delta=_pair(m, delta, den),
                  solves=_map(zip(*solved, strict=True), lambda x: _pair(m, x, det)),
                  exact_covariance_one_round=law.covariance(m, _word))
    if len(names) <= 4:
        diag = (block[0][0], block[0][1], block[1][1], det)
        cond, residuals = _diagnostics(m, diag, rhs, solved)
        return m.finish(direct=direct, condition_inf=cond, residuals=residuals)
    return m.finish(direct=direct, residuals=[dict(exact=_pair(m, 0, 1)) for _ in rhs])


def condition(request):
    """Compute simultaneous conditioning on a decoded trusted request.

    Return exact and stored fields, residuals and resource observations.
    BlockRefusal signals domain, representation or resource refusal.
    Failed exact divisions or residuals raise ArithmeticError.
    """
    m = _Meter()
    try:
        return _direct(m, request)
    except BlockRefusal as exc:
        exc.meter = m.stats()
        raise
