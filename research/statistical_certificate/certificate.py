"""Secondary observations on independently authenticated, trusted synthetic records.

No I/O, routing or ASC imports. Canonical byte comparisons preserve signed words
and distinguish true from 1. Public inputs are small, already decoded JSON trees
within the limits of the original readers. See README for the trust boundary.
"""
from fractions import Fraction as F
from hashlib import sha256
from itertools import permutations
import json
import math
import re
import struct


class Refusal(ValueError):
    """Discard the observation. Never fall back to an alternate route."""


def require(ok, reason):
    if not ok:
        raise Refusal(reason)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, ensure_ascii=True).encode("ascii")


def digest(value):
    return sha256(encode(value)).hexdigest()


def same(a, b, reason):
    require(encode(a) == encode(b), reason)


def pin(x):
    return type(x) is str and re.fullmatch("[0-9a-f]{64}", x) is not None


def matrix(f, rows):
    return [list(map(f, row)) for row in rows]


def trans(rows):
    return list(map(list, zip(*rows, strict=True)))


def dot(u, v):
    return sum((x*y for x, y in zip(u, v, strict=True)), F())


def det(a):
    # Only sizes 1..3 are needed to reconstruct factors.
    n = len(a)
    require(1 <= n <= 3, "DIMENSION")
    result = 0
    for p in permutations(range(n)):
        inversions = sum(i > j for k, i in enumerate(p) for j in p[k+1:])
        result += (-1)**inversions * math.prod(row[j] for row, j in zip(a, p))
    return result


def positive(a):
    if trans(a) != a:
        return False
    while a:
        t = a[0][0]
        if t <= 0:
            return False
        a = [[v - row[0]*s/t for v, s in zip(row[1:], a[0][1:])] for row in a[1:]]
    return True


def exact(w):
    require(type(w) is str and re.fullmatch("[a-f0-9]{16}", w), "WORD")
    x, = struct.unpack(">d", bytes.fromhex(w))
    require(math.isfinite(x), "WORD")
    return F(x)


def rational(x):
    return [hex(x.numerator), hex(x.denominator)]


def dyad(x):
    return [x.numerator, x.denominator.bit_length()-1]


def project(law):
    """Return original unscaled coefficients, exact inputs and pinned dyadics."""
    same(sorted(law), ["observations", "parent", "schema"], "SCHEMA")
    p, obs = law["parent"], law["observations"]
    same(sorted(p), ["coordinates", "df", "family", "location", "scatter", "units"], "PARENT")
    names, df = p["coordinates"], p["df"]
    n, q = len(names), len(obs)
    require(type(names) is list and type(obs) is list, "SCHEMA")
    require((law["schema"] == "ASC-BLOCK-REQUEST-1" and n in (3, 4) and q == 2) or
            (law["schema"] == "ASC-LARGE-REQUEST-1" and n in (5, 6) and q in (2, 3)), "DIMENSION")
    require(all(type(s) is str and re.fullmatch("[A-Za-z_][A-Za-z_0-9]{0,31}", s)
                for s in names) and len(set(names)) == n and p["units"] == "1", "COORDINATES")
    require((p["family"] == "GAUSSIAN" and df is None) or
            (p["family"] == "STUDENT_T" and type(df) is int and 1 <= df <= 1000-q), "FAMILY")
    require(len(p["scatter"]) == n and all(type(r) is list and len(r) == n
            for r in [p["location"], *p["scatter"]]), "SHAPE")
    require(all(sorted(o) == ["coordinate", "value"] and o["coordinate"] in names
                for o in obs), "ORDER")
    observed = [names.index(o["coordinate"]) for o in obs]
    require(len(set(observed)) == q, "ORDER")
    kept = [i for i in range(n) if i not in observed]
    mu = list(map(exact, p["location"]))
    g = matrix(exact, p["scatter"])
    require(positive(g), "PARENT_SPD")
    a = [[g[i][j] for j in observed] for i in observed]
    b = [[exact(o["value"]) - mu[i], *(g[i][k] for k in kept)]
         for o, i in zip(obs, observed)]
    raw = dict(A=matrix(dyad, a), B=matrix(dyad, b))
    outside = any(m.bit_length() > 256 or e > 256
                  for mat in raw.values() for row in mat for m, e in row)
    sid = digest(raw)
    rhs = [digest(["ASC-DYADIC-RHS-1", sid, j, col]) for j, col in enumerate(trans(raw["B"]))]
    pins = dict(request=digest(law), root=digest(p), schedule=digest(obs), system=sid, rhs=rhs)
    return pins, outside, a, b, kept, mu, g


def _proof(a, b, pins):
    """Recover pivot and triangular data via bordered minors of the input."""
    n, p = len(a), len(b[0])
    r = [max(dyad(x)[1] for x in row) for row in a]
    s = [max([0] + [dyad(x)[1]-v for x, v in zip(col, r)]) for col in trans(b)]
    integers = [[int(x * 2**shift) for x in row] for row, shift in zip(a, r)]
    aug = [u+[int(x * 2**(shift+k)) for x, k in zip(v, s)]
           for u, v, shift in zip(integers, b, r)]
    bound = sum(max(x.bit_length() for x in row) for row in aug) + (math.factorial(n)-1).bit_length()
    work = (3*n*n + 4*n*p + 5*p*sum(i*i for i in range(1, n)) + 5*(n+p)*sum(range(n))
            + (n+p)*n*(2*n+3) + (n+p)*(2*n*(n+1)+1) + 6*(n*(n+p)+1))
    require(bound <= 6096 and work <= 65536, "FORECAST")
    order = list(range(n))
    steps, upper = [], []
    previous = 1
    for t in range(n):
        def border(i, j):
            return det([[integers[u][v] for v in [*range(t), j]] for u in order[:t]+[i]])
        weights = {i: border(i, t) for i in order[t:]}
        j = min((k for k in range(t, n) if weights[order[k]]),
                key=lambda k: weights[order[k]].bit_length())
        order[t], order[j] = order[j], order[t]
        pivot = weights[order[t]]
        steps.append([t, j, hex(previous), hex(pivot), [hex(weights[i]) for i in order[t+1:]]])
        upper.append(["0x0"]*t + [hex(border(order[t], k)) for k in range(t, n)])
        previous = pivot
    divisions = sum(k*k for k in range(n))
    tag = digest(["ASC-DYADIC-FACTOR-1", pins["system"], "row", n, pins["rhs"], r, s,
                  bound, work, order, n, [], divisions, steps, upper])
    minor = dict(rows=order, cols=list(range(n)), det=rational(det([a[i] for i in order])))
    return bound, work, dict(row=r, rhs=s), tag, minor


def _linear(linear, a, b, pins, x):
    bound, work, scales, binding, minor = _proof(a, b, pins)
    same(linear["scaling"], scales, "SCALE")
    same(linear["rhs_pins"], pins["rhs"], "RHS")
    same(linear["input"], pins["system"], "PROJECTION")
    same(linear["policy"], ["EXACT", bound], "FORECAST")
    require(linear["strategy"] == "row", "MODE")
    same(linear["binding"], binding, "BINDING")
    m = linear["metrics"]
    require(all(type(v) is int and v > 0 for v in [m["factors"], m["peak_bits"], m["work"],
            m["exact_divisions"], *m["stages"].values()]) and m["factors"] == 1
            and m["peak_bits"] <= 12197 and 2*m["exact_divisions"] <= m["work"]
            and m["work"] == sum(m["stages"].values()) <= work, "METER")
    ans = linear["answer"]
    same(ans["minor"], minor, "MINOR")
    same([ans[k] for k in ("rank", "basis", "free")], [len(a), [], []], "RANK")
    same(ans["columns"], [dict(status="UNIQUE", x=list(map(rational, column)))
                          for column in x], "RESIDUAL")
    return binding


class _Range(ArithmeticError):
    pass


def _word(x):
    try:
        y = float(x)
    except OverflowError as e:
        raise _Range from e
    if not math.isfinite(y) or (x and not y):
        raise _Range
    return struct.pack(">d", y).hex()


def _spd(w):
    if not positive(matrix(exact, w)):
        raise _Range
    return w


def _cov(w, df):
    if df in (1, 2):
        return None
    k = F(1) if df is None else exact(_word(F(df, df-2)))
    return _spd(matrix(lambda v: _word(k*exact(v)) if exact(v) else v, w))


def derive(law, projection):
    """Independent direct identities. Cramer's rule is limited to order 2 or 3."""
    _, _, a, b, kept, mu, g = projection
    d = det(a)
    require(positive(a) and d > 0, "POSITIVE")
    x = []
    for col in trans(b):
        sol = [det([row[:i]+[y]+row[i+1:] for row, y in zip(a, col)])/d
               for i in range(len(a))]
        require([dot(row, sol) for row in a] == col, "EQUATION")
        x.append(sol)
    shift, *cross = trans(b)
    delta = dot(shift, x[0])
    loc = [mu[i]+dot(row, x[0]) for row, i in zip(cross, kept)]
    schur = [[g[i][j]-dot(v, w) for j, w in zip(kept, x[1:])] for i, v in zip(kept, cross)]
    p = law["parent"]
    df = None if p["df"] is None else p["df"]+len(a)
    scale = F(1) if df is None else (p["df"]+delta)/df
    scatter = matrix(lambda y: y*scale, schur)
    cov = scatter if df is None else matrix(lambda y: y*df/(df-2), scatter)
    require(delta >= 0 and positive(schur) and positive(scatter) and positive(cov), "EXACT")
    names = [p["coordinates"][k] for k in kept]
    model = dict(coordinates=names, df=df, location=list(map(rational, loc)),
                 schur=matrix(rational, schur), scatter=matrix(rational, scatter),
                 covariance=matrix(rational, cov))
    target = dict(exact=model, solves=matrix(rational, trans(x)), delta=rational(delta))
    stage = "parent_covariance"
    try:
        _cov(p["scatter"], p["df"])
        stage = "location"
        lm = list(map(_word, loc))
        stage = "schur"
        sm = _spd(matrix(_word, schur))
        stage = "scatter"
        tm = _spd(matrix(_word, scatter))
        stage = "terminal_covariance"
        cm = _cov(tm, df)
        stage = "one_round"
        one = matrix(_word, cov)
    except _Range:
        return stage, target, x
    target.update(words=dict(coordinates=names, df=df, location=lm, schur=sm,
                             scatter=tm, covariance=cm), exact_covariance_one_round=one)
    return "OK", target, x


def _specialist(record, law, stage, target, pins, source):
    if stage != "OK":
        require(record["status"] == "REFUSED" and record["guard"] == "UNREPRESENTABLE"
                and record["category"] == "REPRESENTABILITY"
                and not {"event", "terminal", "direct"}.intersection(record), "STATISTICAL_REFUSAL")
        return None
    require(record["status"] == "OK", "SUCCESS")
    event = record["event"]
    same(event["root"], pins["root"], "PARENT")
    same(event["observations"], law["observations"], "ORDER")
    same(record["direct"]["words"], target["words"], "STORED")
    same(record["direct"], target, "DIRECT")
    same(record["terminal"], dict(schema="ASC-LARGE-TERMINAL-1", words=target["words"]), "TERMINAL")
    same(event["source"], source, "SOURCE")
    same(event["request"], pins["request"], "REQUEST")
    same(event["terminal"], digest(record["terminal"]), "TERMINAL")
    same([item["exact"] for item in record["residuals"]],
         [["0x0", "0x1"]] * len(pins["rhs"]), "SPECIAL_RESIDUAL")
    data = dict(event)
    head = data.pop("history")
    same(head, digest(["ASC-LARGE-DIRECT-2", data]), "HISTORY")
    return head


_BOOK = "b9d888b62a81c05b6ab4526778e0de01c115c4381ab554ea9cf36b60c435e600"


def observe(law, shadow, specialist, *, enrollment, book):
    """Return canonical certificate bytes for a completed pair or raise Refusal.

    The pinned 386-entry book supplies two digests. approved authenticates the detached enrollment. completed authenticates both
    entire exit records after independent audit, including any specialist refusal.
    Neither pin may be issued by a producer. Neither may be replaced on failure.
    """
    try:
        require(type(book) is dict and len(book) == 386 and all(type(i) is int for i in book)
                and digest(book) == _BOOK, "REGISTRY")
        require(type(enrollment["ordinal"]) is int and enrollment["ordinal"] in book, "INDEX")
        approved, completed = book[enrollment["ordinal"]]
        require(pin(approved) and digest(enrollment) == approved, "APPROVAL")
        require(pin(completed), "POST")
        same(digest(law), enrollment["request"], "REQUEST")
        projection = project(law)
        pins, outside, a, b = projection[:4]
        same(pins, enrollment["pins"], "PROJECTION")
        outputs = []
        for role, row in (("shadow", shadow), ("large", specialist)):
            m, o = row["meta"], row["observation"]
            arm = enrollment[role]
            src, launch = arm["source"], arm["launch"]
            bound = o["bound"]
            require(pin(launch) and m["launch"] == launch == bound["execution"], "INVOCATION")
            same(bound["authorized"], digest(pins if role == "shadow" else
                                            dict(request=pins["request"])), "AUTHORITY")
            same(bound["input"], pins["request"], "REQUEST")
            same(bound["source"], digest(src), "SOURCE")
            same(o["runtime"], src["runtime"], "RUNTIME")
            same([o["guard"], o["modules"]], [src["filter"], src["modules"]], "CLOSURE")
            same([m["returncode"], m["reaped"], o["opens"], o["denied"]], [0, True, 0, [13,13]], "EXIT")
            outputs.append(bound["result"])
        require(shadow["meta"]["launch"] != specialist["meta"]["launch"], "INVOCATION")
        stage, target, x = derive(law, projection)
        same([stage, digest(target)], [enrollment["stage"], enrollment["target"]], "REFERENCE")
        if outside:
            same(outputs[0], {"refuse": "COEFFICIENT"}, "EXCLUSION")
            binding = None
        else:
            binding = _linear(outputs[0]["linear"], a, b, pins, x)
        history = _specialist(outputs[1], law, stage, target, pins, digest(enrollment["large"]["source"]))
        for row in (shadow, specialist):
            o = row["observation"]
            same(digest(o["bound"]), o["output"], "BOUND")
            same(digest(o), row["meta"]["stdout"], "STDOUT")
        same(digest(["ASC-E-EXIT-1", approved, shadow, specialist]), completed, "DETACHED")
        return encode(dict(schema="ASC-OFFLINE-WITNESS-1", approved=approved, completed=completed,
                           pins=pins, factor=binding, rhs_checked=0 if outside else len(x),
                           scope="COEFFICIENT_EXCLUSION" if outside else "UNIQUE_WITNESS",
                           historical_stage=stage, target=digest(target), history=history))
    except Refusal:
        raise
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError) as exc:
        raise Refusal("MALFORMED") from exc


def verify(receipt, *args, **kwargs):
    """Reject any mismatch. Return no terminal, answer or authorization."""
    require(type(receipt) is bytes and len(receipt) <= 4096, "FRAME")
    require(receipt == observe(*args, **kwargs), "RECEIPT")

