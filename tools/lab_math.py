"""Fixed synthetic trials for the offline ASC lab. No dispatch or data interface.

Use only as an isolated child of the reviewed laboratory supervisor. Two tiny
integer systems and diagonal unit-scatter laws have closed form solutions.
Runtime is bounded by the fixed trial inventory and the original producer guards.
"""
from fractions import Fraction
import hashlib
import json
import struct
import sys


def wire(item):
    return json.dumps(item, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def pin(data):
    return hashlib.sha256(data).hexdigest()


def check(valid):
    if not valid:
        raise ValueError("fixed trial mismatch")


def row(case, expected, observed, detail):
    check(expected == observed)
    return dict(case=case, expected=expected, observed=observed, proof=pin(wire(detail)))


def factor_inputs():
    for name, a, b in (("full", [[1, 0], [0, 1]], [[3], [-1]]),
                       ("singular", [[0, 0], [0, 1]], [[0, 1], [1, 0]])):
        f = lambda m: [[[i, 0] for i in r] for r in m]
        yield name, wire(dict(A=f(a), B=f(b)))


def factor(pins):
    from asc.exact_factor import solve_wire
    rows = []
    for name, data in factor_inputs():
        enrolled, columns = pins[name]
        raw = solve_wire(data, enrolled, rhs_pins=tuple(columns))
        parsed = json.loads(raw)
        check(wire(parsed) == raw)
        answer = parsed["answer"]
        unit, zero = ["0x1", "0x1"], ["0x0", "0x1"]
        if name == "full":
            # I x = b. The determinant is one and the kernel is empty.
            expected = dict(rank=2, free=[], basis=[],
                            minor=dict(rows=[0, 1], cols=[0, 1], det=unit),
                            columns=[dict(status="UNIQUE", x=[["0x3", "0x1"], ["-0x1", "0x1"]])])
        else:
            # diag(0,1) has kernel span(e1). For rhs e1, e1 is the normalized left witness.
            expected = dict(rank=1, free=[0], basis=[[unit, zero]],
                            minor=dict(rows=[1], cols=[1], det=unit),
                            columns=[dict(status="AFFINE", x=[zero, unit]),
                                     dict(status="INCONSISTENT", y=[unit, zero])])
        check(wire(answer) == wire(expected))
        for i, target in enumerate(expected["columns"]):
            rows.append(row(name+"."+str(i), target["status"], answer["columns"][i]["status"],
                            [enrolled, columns[i], answer]))
    return rows


def word(q):
    return struct.pack(">d", float(q)).hex()


def diagonal(n, transform, scale=1):
    return [[transform(scale if i == j else 0) for j in range(n)] for i in range(n)]


def conditioning_inputs():
    for n, count in ((7, 3), (7, 4), (8, 4), (8, 3)):
        for family in ("GAUSSIAN", "STUDENT_T"):
            axes = list("ABCDEFGH"[:n])
            parent = dict(coordinates=axes, family=family, df=4 if family == "STUDENT_T" else None,
                          location=[word(0)]*n, scatter=diagonal(n, word), units="1")
            obs = [dict(coordinate=axis, value=word(1)) for axis in axes[:count]]
            yield f"{family}.{n}.{count}", wire(dict(schema="ASC-X44-REQUEST-1",
                                                     parent=parent, observations=obs))


def conditioning(pins, source):
    from asc.x44_event import propose
    rows = []
    for name, data in conditioning_inputs():
        check(pin(data) == pins[name])
        result = propose(data, source, pins[name], source)
        family, n, count = name.split(".")
        if (n, count) == ("8", "3"):
            check(result["status"] == "REFUSED" and "terminal" not in result)
            rows.append(row(name, "OBSERVATION_COUNT", result["guard"], [pins[name], result]))
            continue
        # Zero cross-block implies unchanged means and Schur complement.
        # delta = count, so Student scatter multiplier equals exactly one.
        axes = list("ABCDEFGH"[int(count):int(n)])
        df = 4+int(count) if family == "STUDENT_T" else None
        covariance = Fraction(df, df-2) if df else Fraction(1)

        def target(transform):
            unit = diagonal(len(axes), transform)
            return dict(coordinates=axes, df=df, location=[transform(0)]*len(axes),
                        schur=unit, scatter=unit, covariance=diagonal(len(axes), transform, covariance))

        absolute = target(lambda q: [hex(q.numerator), hex(q.denominator)])
        stored = target(word)
        check(wire(result["direct"]["exact"]) == wire(absolute))
        check(wire(result["terminal"]["words"]) == wire(stored))
        check(result["event"]["source"] == source and result["event"]["request"] == pins[name])
        rows.append(row(name, "OK", result["status"], [pins[name], absolute, stored]))
    bad = ("0" if source[0] != "0" else "1")+source[1:]
    name, data = next(conditioning_inputs())
    for code, presented, body in (("SOURCE_PIN", bad, data), ("REQUEST_PIN", source, data+b" ")):
        refusal = propose(body, presented, pins[name], source)
        check(refusal["status"] == "REFUSED" and "terminal" not in refusal)
        rows.append(row(code, code, refusal["guard"], refusal))
    return rows


def main(profile, revision, enrollment):
    """Fixed inputs only. No operator expressions, imports or arguments from the plan."""
    sys.path[:0] = ["/src", "/src/tools"]
    if profile == "r45":
        rows = factor(json.loads(enrollment))
    elif profile == "x44":
        rows = conditioning(json.loads(enrollment), pin(wire(["LAB-R46", revision])))
    elif profile == "batch":
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 2**20, 512 * 2**20))
        from lab_batch import run
        rows = run()
    elif profile == "external":
        from lab_regression import run
        rows = run()
    else:
        raise ValueError("unsupported profile")
    print(wire(rows).decode("ascii"))


if __name__ == "__main__":
    main(*sys.argv[1:])
