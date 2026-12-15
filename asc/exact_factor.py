"""Internal exact dyadic systems for trusted ASC developer experiments.

One call owns one immutable factor and its authorized RHS columns. The
explicit comparison modes remain research controls. See the registered
contract and resource proof in research/r45_a01. No public SDK routing.
"""
from collections import namedtuple
import hashlib
import json
import math
import time


_VERSION = "ASC-DYADIC-FACTOR-1"
_MAX_BITS = 12288
_MAX_WORK = 65536
_MAX_OUTPUT = 524288


class _Refusal(ValueError):
    """A registered guard failed. No part of an answer may escape."""


def _require(condition, guard):
    if not condition:
        raise _Refusal(guard)


def _frame(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, ensure_ascii=True).encode("ascii")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


class _Meter:
    """Count arithmetic operations in the fixed model of BOUNDS.md."""

    def __init__(self):
        self.work = self.bits = self.divisions = self.factors = 0
        self.stages = {}
        self.phase = "scale"

    def __call__(self, x):
        self.work += 1
        self.stages[self.phase] = self.stages.get(self.phase, 0) + 1
        self.bits = max(self.bits, x.bit_length())
        _require(self.bits <= _MAX_BITS and self.work <= _MAX_WORK, "RESOURCE")
        return x

    def divide(self, value, by):
        _require(by != 0, "ZERO_DIVISOR")
        quotient, remainder = divmod(value, by)
        self(quotient)
        self(remainder)
        _require(remainder == 0, "INEXACT_DIVISION")
        self.divisions += 1
        return quotient

    def rational(self, value, denominator):
        _require(denominator != 0, "ZERO_DENOMINATOR")
        if denominator < 0:
            value, denominator = -value, -denominator
        common = self(math.gcd(value, denominator))
        return [hex(self.divide(value, common)), hex(self.divide(denominator, common))]

    def dot(self, row, vector):
        total = 0
        for a, x in zip(row, vector, strict=True):
            total = self(total + self(a * x))
        return total

    def report(self):
        return dict(peak_bits=self.bits, work=self.work, stages=self.stages,
                    exact_divisions=self.divisions, factors=self.factors)


def _parse(data):
    # Bound nesting before materialization. An invalid string containing
    # delimiters cannot reset the depth of the enclosing document.
    _require(data.isascii(), "WIRE")
    depth = 0
    quoted = escaped = False
    for c in data:
        if escaped:
            escaped = False
        elif quoted and c == 92:
            escaped = True
        elif c == 34:
            quoted = not quoted
        elif not quoted and c in (91, 123):
            depth += 1
            _require(depth <= 5, "WIRE")
        elif not quoted and c in (93, 125):
            depth -= 1
            _require(depth >= 0, "WIRE")
    try:
        obj = json.loads(data)
        canonical = _frame(obj)
    except (ValueError, RecursionError):
        raise _Refusal("WIRE") from None
    _require(canonical == data and type(obj) is dict and set(obj) == {"A", "B"}, "WIRE")
    a, b = obj["A"], obj["B"]
    _require(type(a) is list and type(b) is list and b and type(b[0]) is list, "ARRAY")
    n, p = len(a), len(b[0])
    _require(2 <= n <= 12 and 1 <= p <= 6 and len(b) == n and
             all(type(row) is list and len(row) == width for matrix, width in
                 ((a, n), (b, p)) for row in matrix), "SHAPE")
    for row in a + b:
        for pair in row:
            _require(type(pair) is list and len(pair) == 2 and
                     all(type(i) is int for i in pair), "PAIR")
            x, e = pair
            _require(x.bit_length() <= 256 and 0 <= e <= 256, "COEFFICIENT")
            _require(not e or x % 2, "NONCANONICAL")
    return tuple(tuple(map(tuple, row)) for row in a), tuple(
        tuple(map(tuple, col)) for col in zip(*b))


def _forecast(a, columns, strategy):
    """Bound every minor of the full scaled augmentation before shifting."""
    n, p = len(a), len(columns)
    r = tuple(max(e for _, e in row) for row in a)
    if strategy == "matrix":
        r = (max(r),) * n
    k = tuple(max(0, max(e - shift for (_, e), shift in zip(col, r)))
              for col in columns)
    heights = [1] * n
    for i, row in enumerate(a):
        for x, e in row:
            if x:
                heights[i] = max(heights[i], x.bit_length() + r[i] - e)
        for col, s in zip(columns, k):
            x, e = col[i]
            if x:
                heights[i] = max(heights[i], x.bit_length() + r[i] + s - e)
    minor = sum(heights) + (math.factorial(n) - 1).bit_length()
    # Charge every enrolled RHS even on a deficient matrix.
    work = (3*n*n + 4*n*p + 5*p*sum(i*i for i in range(1, n))
            + 5*(n+p)*sum(range(n)) + (n+p)*n*(2*n+3)
            + (n+p)*(2*n*(n+1)+1) + 6*(n*(n+p)+1))
    return r, k, minor, work


class _Local:
    __slots__ = ()

    def __reduce_ex__(self, protocol):
        raise TypeError("Request-local factors cannot be persisted")


_Request = namedtuple("_Request", "token digest strategy original columns pins r k minor work")
_Step = namedtuple("_Step", "column swap previous pivot weights")
_Factor = namedtuple("_Factor", "request upper steps last permutation rank free divisions binding")
_Vector = namedtuple("_Vector", "numerators denominator inconsistent")


def _enroll(data, authorized_digest, rhs_pins, strategy):
    _require(type(data) is bytes and len(data) <= 16384, "BYTES")
    digest = _hash(data)
    _require(type(authorized_digest) is str and authorized_digest == digest, "AUTH")
    a, columns = _parse(data)
    r, k, minor, work = _forecast(a, columns, strategy)
    if minor > 6096:
        return minor, None
    _require(work <= _MAX_WORK, "RESOURCE")
    pins = tuple(_hash(_frame(["ASC-DYADIC-RHS-1", digest, i, col]))
                 for i, col in enumerate(columns))
    _require(type(rhs_pins) is tuple and all(type(h) is str for h in rhs_pins)
             and pins == rhs_pins, "RHS_PIN")
    return minor, _Request(_Local(), digest, strategy, a, columns, pins, r, k, minor, work)


def _scale(m, request):
    """Scale A for elimination and form independent grids for verification."""
    scaled, grid, transformed, rhs_grid = [], [], [], []
    for row, shift in zip(request.original, request.r, strict=True):
        a = tuple(m(x << (shift - e)) for x, e in row)
        g = tuple(m(x << (256 - e)) for x, e in row)
        _require(all(m(u << (256 - shift)) == v for u, v in zip(a, g)), "SCALING")
        scaled.append(a)
        grid.append(g)
    for col, s in zip(request.columns, request.k, strict=True):
        b = tuple(m(x << (t + s - e)) for (x, e), t in zip(col, request.r))
        g = tuple(m(x << (256 - e)) for x, e in col)
        _require(all(m(u << (256 - t)) == m(v << s)
                     for u, v, t in zip(b, g, request.r)), "SCALING")
        transformed.append(b)
        rhs_grid.append(g)
    return tuple(scaled), tuple(transformed), tuple(grid), tuple(rhs_grid)


def _update(m, pivot, x, weight, y, previous):
    return m.divide(m(m(pivot*x) - m(weight*y)), previous)


def _decompose(m, a, request):
    """Bareiss factor in original column order with dynamic row swaps."""
    m.phase = "factor"
    m.factors += 1
    before = m.divisions
    n = len(a)
    h = [list(row) for row in a]
    order = list(range(n))
    steps, pivots = [], []
    previous = 1
    for c in range(n):
        i = len(steps)
        candidates = [j for j in range(i, n) if h[j][c]]
        if not candidates:
            continue
        j = min(candidates, key=lambda idx: h[idx][c].bit_length())
        h[i], h[j] = h[j], h[i]
        order[i], order[j] = order[j], order[i]
        pivot = h[i][c]
        weights = tuple(row[c] for row in h[i+1:])
        steps.append(_Step(c, j, previous, pivot, weights))
        pivots.append(c)
        for row in h[i+1:]:
            for t in range(c+1, n):
                row[t] = _update(m, pivot, row[t], row[c], h[i][t], previous)
            row[c] = 0
        previous = pivot
    divisions = m.divisions - before
    rank = len(steps)
    free = tuple(c for c in range(n) if c not in pivots)
    proof = [(s.column, s.swap, hex(s.previous), hex(s.pivot),
              [hex(w) for w in s.weights]) for s in steps]
    binding = _hash(_frame([_VERSION, request.digest, request.strategy, n,
                            request.pins, request.r, request.k, request.minor,
                            request.work, order, rank, free, divisions, proof,
                            [[hex(x) for x in row] for row in h]]))
    return _Factor(request, tuple(map(tuple, h)), tuple(steps), previous,
                   tuple(order), rank, free, divisions, binding)


def _replay(m, f, values):
    v = list(values)
    for i, step in enumerate(f.steps):
        v[i], v[step.swap] = v[step.swap], v[i]
        for j, w in enumerate(step.weights, i+1):
            v[j] = _update(m, step.pivot, v[j], w, v[i], step.previous)
    return v


def _back(m, f, transformed, shift, free=None):
    """Solve in units of the selected pivot minor, then undo the RHS shift."""
    m.phase = "backsolve"
    n = len(f.upper)
    x = [0] * n
    if free is not None:
        x[free] = f.last
    for i in range(f.rank-1, -1, -1):
        c = f.steps[i].column
        row = f.upper[i]
        v = m(f.last * transformed[i])
        for j in range(c+1, n):
            v = m(v - m(row[j] * x[j]))
        x[c] = m.divide(v, row[c])
    return _Vector(tuple(x), m(f.last << shift), False)


class _Session:
    """Issue, use and expire only the factor enrolled by this invocation."""

    __slots__ = ("request", "a", "rhs", "current", "identity")

    def __init__(self, request, a, rhs):
        self.request = request
        self.a = a
        self.rhs = rhs
        self.current = self.identity = None

    def issue(self, m):
        _require(self.request is not None, "STALE_FACTOR")
        f = _decompose(m, self.a, self.request)
        _require(self.current is None or self.current.binding == f.binding, "STALE_FACTOR")
        self.current = f
        return f

    def apply(self, m, f, j, col):
        _require(f is self.current and f is not None and
                 f.request is self.request, "STALE_FACTOR")
        _require(type(j) is int and 0 <= j < len(self.rhs) and
                 col is self.rhs[j], "STALE_RHS")
        m.phase = "apply"
        v = _replay(m, f, col)
        s = self.request.k[j]
        n = len(col)
        bad = next((i for i in range(f.rank, n) if v[i]), None)
        if bad is None:
            return _back(m, f, v, s)
        m.phase = "certify"
        if self.identity is None:
            self.identity = tuple(_replay(m, f, [int(i == t) for i in range(n)])
                                  for t in range(n))
        left = tuple(m(w[bad] << (t+s)) for w, t in zip(self.identity, self.request.r))
        return _Vector(left, v[bad], True)

    def expire(self):
        self.request = self.a = self.rhs = self.current = self.identity = None


def _solve(m, request, a, rhs, repeat):
    session = _Session(request, a, rhs)
    try:
        f = session.issue(m)
        results = []
        for i, col in enumerate(rhs):
            if repeat and i:
                f = session.issue(m)
            results.append(session.apply(m, f, i, col))
        basis = [_back(m, f, [0]*len(a), 0, j) for j in f.free]
        return f, results, basis
    finally:
        session.expire()


def _residual(m, grid, column, vector):
    """Check the original dyadic equations, including y^T b = 1."""
    x, den, inconsistent = vector
    _require(den and len(x) == len(grid), "CERTIFICATE")
    if inconsistent:
        _require(all(m.dot(x, c) == 0 for c in zip(*grid)), "LEFT_NULL")
        _require(m.dot(x, column) == m(den << 256), "CONTRADICTION")
    else:
        _require(all(m.dot(row, x) == m(den * y)
                     for row, y in zip(grid, column, strict=True)), "RESIDUAL")


def _certificate(m, f, results, basis, grid, rhs_grid):
    m.phase = "verify"
    n = len(grid)
    cols = tuple(step.column for step in f.steps)
    rows = f.permutation[:f.rank]
    _require(f.rank == len(cols) == len(rows) and f.last != 0
             and tuple(sorted(set(cols))) == cols
             and tuple(sorted(f.permutation)) == tuple(range(n))
             and f.free == tuple(j for j in range(n) if j not in cols)
             and all(s.pivot and f.upper[i][s.column] == s.pivot
                     for i, s in enumerate(f.steps))
             and f.last == (f.steps[-1].pivot if cols else 1), "RANK")
    _require(len(results) == len(rhs_grid), "RHS_COUNT")
    for vector, col in zip(results, rhs_grid):
        if not vector.inconsistent:
            _require(all(vector.numerators[j] == 0 for j in f.free), "PARTICULAR")
        _residual(m, grid, col, vector)
    _require(len(basis) == len(f.free), "BASIS")
    for v, j in zip(basis, f.free):
        _require(not v.inconsistent and all(v.numerators[k] ==
                 (v.denominator if j == k else 0) for k in f.free), "BASIS")
        _residual(m, grid, (0,)*n, v)

    m.phase = "normalize"

    def normalized(v):
        return [m.rational(x, v.denominator) for x in v.numerators]

    shift = sum(f.request.r[i] for i in rows)
    minor = dict(rows=rows, cols=cols, det=m.rational(f.last, m(1 << shift)))
    columns = [dict(status="INCONSISTENT", y=normalized(v)) if v.inconsistent else
               dict(status="UNIQUE" if f.rank == n else "AFFINE", x=normalized(v))
               for v in results]
    return dict(rank=f.rank, free=f.free, basis=[normalized(v) for v in basis],
                minor=minor, columns=columns)


def solve_wire(data, authorized_digest, *, rhs_pins, mode="row-share", timing=None):
    """Return one exact response or a refusal for a previously enrolled request.

    The trusted controller supplies the independently approved lowercase
    SHA-256 string and tuple of indexed RHS pins. No deserialized factor
    enters the API. The optional list receives one factor-and-solve timing
    (ns) only upon success. Explicit matrix-share and row-repeat modes are
    performance controls. Never retry an exhaustion with a different mode.
    """
    m = _Meter()
    digest = _hash(data) if type(data) is bytes and len(data) <= 16384 else None
    try:
        _require(type(mode) is str and mode in
                 ("row-share", "matrix-share", "row-repeat"), "MODE")
        strategy = "matrix" if mode == "matrix-share" else "row"
        minor, request = _enroll(data, authorized_digest, rhs_pins, strategy)
        if request is None:
            return _frame(dict(input=digest, policy=["FORECAST", minor],
                               strategy=strategy, metrics=m.report()))
        a, rhs, grid, rhs_grid = _scale(m, request)
        start = time.perf_counter_ns() if timing is not None else 0
        factor, results, basis = _solve(m, request, a, rhs, mode == "row-repeat")
        duration = time.perf_counter_ns() - start if timing is not None else 0
        answer = _certificate(m, factor, results, basis, grid, rhs_grid)
        _require(m.work <= request.work and m.bits <= max(2*minor+5, minor+1029, 3073),
                 "RESOURCE")
        out = _frame(dict(input=digest, policy=["EXACT", minor], strategy=strategy,
                          scaling=dict(row=request.r, rhs=request.k),
                          rhs_pins=request.pins, binding=factor.binding,
                          answer=answer, metrics=m.report()))
        _require(len(out) <= _MAX_OUTPUT, "OUTPUT")
    except _Refusal as exc:
        return _frame(dict(input=digest, policy=[str(exc), None], metrics=m.report()))
    if timing is not None:
        timing.append(duration)
    return out
