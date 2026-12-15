"""Isolated smoke profile for the accepted four-slot policy, with fixed inputs only.

The outer laboratory plan authorizes the profile, reviewed script and limits.
These static tickets bind *individual* slots within that plan. No service,
file input API, arbitrary expressions, persistent factors or numeric tolerances.
This profile tests atomicity and exact arithmetic in an independent fixture.
It cannot replace the 188-launch qualification and its process controls.
"""
import hashlib
import json
from pathlib import Path
import time
import types

CASES = {
    "four_slot": "VERIFIED",
    "duplicate_ticket": "DUPLICATE",
    "out_of_order": "ORDER",
    "substitution": "AUTHORITY",
    "late_refusal": "VOID_ALL",
    "stale_answer": "REFUSED",
}
_SOLVER = "e653c7afc0624e8c3d733b2f13d6e0cf934c820405847641f380b578912723f7"
_EPOCH = "ASC-R46-FOUR-SMOKE-1"
_FIRST = (((2, 1), (1, -1)), ((7, 1), (2, -4)))
_DATA = (_FIRST, (((1, 2), (2, 4)), ((3, 1), (6, 3))),
         (((4, 1), (2, 3)), ((-3,), (1,))), _FIRST)
_INVALID = (((1,),), ((1,),))
_GOOD = "fd7a992fddf13469dcba392292cb67a81adf39940f3e05d56f8f18bf4827ca61"
_LATE = "9fe63e1ca52fb06693aeb85360cd340a6c5b43498ba0d754124b4bcb8258b625"


def _need(condition):
    if not condition:
        raise ValueError("batch smoke failed")


def _raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _slots(tag, data):
    rows = []
    for position, (a, b) in enumerate(data):
        obj = {k: [[[n, 0] for n in row] for row in matrix]
               for k, matrix in (("A", a), ("B", b))}
        wire = _raw(obj)
        pin = _hash(wire)
        rhs = tuple(_hash(_raw(["ASC-DYADIC-RHS-1", pin, i, column]))
                    for i, column in enumerate(zip(*obj["B"])))
        ticket = _hash(_raw([_EPOCH, tag, position, _SOLVER, "row-share", pin, rhs]))
        rows.append((position, ticket, wire, pin, rhs))
    return tuple(rows)


def _authority(rows):
    return _hash(_raw([[i, t, h, rhs] for i, t, _, h, rhs in rows]))


def _call(program, wire, pin, rhs):
    # The digest-checked source is a fixed dependency of the laboratory.
    # Discard the complete solver namespace before proceeding to the next slot.
    module = types.ModuleType("asc.exact_factor")
    try:
        exec(program, vars(module))
        return module.solve_wire(wire, pin, rhs_pins=rhs, mode="row-share")
    finally:
        vars(module).clear()


def _batch(rows, approved, program):
    _need(1 <= len(rows) <= 4 and sum(len(r[2]) for r in rows) <= 4 * 16384)
    if len({r[1] for r in rows}) != len(rows):
        return "DUPLICATE", (), ()
    if any(i != r[0] for i, r in enumerate(rows)):
        return "ORDER", (), ()
    if _authority(rows) != approved or any(_hash(r[2]) != r[3] for r in rows):
        return "AUTHORITY", (), ()
    provisional = ()
    receipts = ()
    total = 0
    for _, ticket, wire, pin, rhs in rows:
        started = time.monotonic_ns()
        _need(len(wire) <= 16384)
        raw = _call(program, wire, pin, rhs)
        v = json.loads(raw)
        _need(_raw(v) == raw and v["input"] == pin)
        metrics = v["metrics"]
        total += metrics["work"]
        _need(metrics["work"] <= 65536 and metrics["peak_bits"] <= 12288 and total <= 262144)
        receipts += ((ticket, _hash(raw), v["policy"][0]),)
        _need(time.monotonic_ns() - started <= 10**9)
        if v["policy"][0] != "EXACT":
            return "VOID_ALL", (), receipts
        _need(v["strategy"] == "row" and metrics["factors"] == 1 and tuple(v["rhs_pins"]) == rhs)
        provisional += (raw,)
    _need(sum(map(len, provisional)) + len(_raw(receipts)) <= 524288)
    return "PROVISIONAL", provisional, receipts


def _integer(x):
    return [hex(x), "0x1"]


def _vector(*xs):
    return [_integer(x) for x in xs]


def _reference(a, b):
    """Cramer's rule or a proportional second row, using only the original integers."""
    (p, q), (r, s) = a
    determinant = p * s - q * r
    rank = 2 if determinant else 1
    columns = []
    for u, v in zip(*b):
        if determinant:
            x, dx = divmod(s * u - q * v, determinant)
            y, dy = divmod(p * v - r * u, determinant)
            _need(dx == dy == 0)
            columns.append({"status": "UNIQUE", "x": _vector(x, y)})
        elif v == 2 * u:
            _need((p, q, r, s) == (1, 2, 2, 4))
            columns.append({"status": "AFFINE", "x": _vector(u, 0)})
        else:
            _need((p, q, r, s) == (1, 2, 2, 4) and v - 2 * u == 1)
            columns.append({"status": "INCONSISTENT", "y": _vector(-2, 1)})
    return dict(rank=rank, free=[] if determinant else [1],
                basis=[] if determinant else [_vector(-2, 1)], columns=columns)


def _validate(rows, outputs, receipts):
    _need(len(rows) == len(outputs) == len(receipts) == len(_DATA))
    proofs = []
    for slot, raw, receipt, (a, b) in zip(rows, outputs, receipts, _DATA, strict=True):
        _need(receipt == (slot[1], _hash(raw), "EXACT"))
        obs = json.loads(raw)
        _need(obs["input"] == slot[3] and tuple(obs["rhs_pins"]) == slot[4])
        ans = obs["answer"]
        minor = ans.pop("minor")
        _need(_raw(ans) == _raw(_reference(a, b)))
        i, j = minor["rows"], minor["cols"]
        rank = ans["rank"]
        _need(len(i) == len(j) == rank)
        _need(all(type(t) is int and t in (0, 1) for t in i + j))
        det = a[i[0]][j[0]]
        if rank == 2:
            det = det * a[i[1]][j[1]] - a[i[0]][j[1]] * a[i[1]][j[0]]
        _need(det != 0 and minor["det"] == _integer(det))
        proofs.append((slot[1], ans, minor))
    _need(outputs[0] == outputs[3] and rows[0][1] != rows[3][1])
    return proofs


def run():
    """Return six bounded, ordered smoke checks or fail without partial release."""
    src = (Path(__file__).resolve().parents[1] / "asc" / "exact_factor.py").read_bytes()
    _need(_hash(src) == _SOLVER)
    code = compile(src, "asc/exact_factor.py", "exec", dont_inherit=True)
    rows = _slots("GOOD", _DATA)
    late = _slots("LATE", _DATA[:3] + (_INVALID,))
    _need(_authority(rows) == _GOOD and _authority(late) == _LATE)
    checks = []

    def record(name, actual, proof):
        _need(CASES[name] == actual)
        checks.append(dict(case=name, expected=CASES[name], observed=actual,
                           proof=_hash(_raw([_EPOCH, name, actual, proof]))))

    status, outputs, receipts = _batch(rows, _GOOD, code)
    _need(status == "PROVISIONAL")
    proof = _validate(rows, outputs, receipts)
    record("four_slot", "VERIFIED", proof)
    for name, altered in (("duplicate_ticket", rows[:3] + (rows[0],)),
                          ("out_of_order", rows[::-1]),
                          ("substitution", rows[:3] + (late[3],))):
        reason, released, attempted = _batch(altered, _GOOD, code)
        _need(not released and not attempted)
        record(name, reason, [_GOOD, _authority(altered)])
    reason, released, attempted = _batch(late, _LATE, code)
    _need(not released and len(attempted) == 4)
    _need([a[2] for a in attempted] == ["EXACT", "EXACT", "EXACT", "SHAPE"])
    _need([a[1] for a in attempted[:3]] == [a[1] for a in receipts[:3]])
    record("late_refusal", reason, [_LATE, attempted])
    stale = outputs[:1] + (outputs[2],) + outputs[2:]
    try:
        _validate(rows, stale, receipts)
    except ValueError:
        record("stale_answer", "REFUSED", [_hash(stale[1]), receipts[1][1]])
    else:
        raise ValueError("substituted answer accepted")
    return checks
