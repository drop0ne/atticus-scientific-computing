"""Fixed developer regression check on three generated, dimensionless aggregates.

Source: NIST/ITL StRD Wampler1 and Wampler3, R. H. Wampler (1970).
https://www.itl.nist.gov/div898/strd/lls/data/Wampler1.shtml
https://www.itl.nist.gov/div898/strd/lls/data/Wampler3.shtml

This profile replays registered moments. It does not fetch, ship or validate
raw observations. Its detached response commitments predate execution.
The third response is Wampler3 plus 2 - 3x. These data have no uncertainty
interpretation here. No NIST endorsement or general regression API.
"""

import hashlib
import json


CASES = {
    "Wampler1": "UNIQUE.SSE0",
    "Wampler3": "UNIQUE.SSE83554268",
    "Wampler3Shift": "UNIQUE.SSE83554268",
    "regression-binding": "REFUSED",
    "rhs-substitution": "REFUSED",
}
_ORDER = ("Wampler1", "Wampler3", "Wampler3Shift")
_REQUEST = "b87806a0f12f71a94a3824c52a383b6a0ac667060819b0efa6e522ffa26fc7d2"
_PINS = (
    "0b6946826e2efb4e580430358f65e2b749c2504ed3fd5e6a66b42bee5255cbd5",
    "5905b97e719109f633180fe92852d607aadd17c6684a975deaf0c9924c360076",
    "12a61c7e6405d42c8cbe75108c8b260893ba5cada46568e171fff9202ba2b5b3",
)
_RESPONSES = (
    ("d93cfab0ef585f1c8438d1430da8df9f39c38b1b01de2727a589b8ac4b1b7c28", 26990173657159),
    ("29884bf7e00d11cab94c5b410b6893cb35f500a60e8cd89e33bb3aed553f4ebb", 26990257211427),
    ("3b789c81e6f6b2b56f85daed49e4584565c1778fae08374fcc221fc3bcb14311", 26988932293753),
)
_DET = 1677193579511831114542448640000


def _encode(x):
    return json.dumps(x, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def _digest(x):
    return hashlib.sha256(_encode(x)).hexdigest()


def _check(condition):
    if not condition:
        raise ValueError("regression contract mismatch")


def _enrolled(i, y_hash, energy):
    # X^T y alone does not authenticate y, or even y^T y.
    return type(energy) is int and _RESPONSES[i] == (y_hash, energy)


def _record(case, observed, evidence):
    _check(observed == CASES[case])
    return dict(case=case, expected=CASES[case], observed=observed,
                proof=_digest([case, observed, _REQUEST, evidence]))


def _prepare():
    # The 21 abscissas are the integers from 0 to 20. Only aggregate
    # moments and separately enrolled identity digests are required.
    gram = [[sum(x ** (i+j) for x in range(21)) for j in range(6)] for i in range(6)]
    b = [13103167, 229558956, 4106845446, 74647573242, 1373802809082, 25537373767266]
    shifted = [v + 2*r[0] - 3*r[1] for v, r in zip(b, gram, strict=True)]
    rhs = [[value, value, changed] for value, changed in zip(b, shifted, strict=True)]
    payload = {k: [[[v, 0] for v in row] for row in matrix]
               for k, matrix in (("A", gram), ("B", rhs))}
    _check(_digest(payload) == _REQUEST)
    for i, col in enumerate(zip(*payload["B"])):
        _check(_digest(["ASC-DYADIC-RHS-1", _REQUEST, i, col]) == _PINS[i])
    return _encode(payload), gram, rhs


def _verify(result, gram, rhs):
    _check(result["input"] == _REQUEST and tuple(result["rhs_pins"]) == _PINS)
    _check(result["strategy"] == "row" and result["policy"] == ["EXACT", 217])
    _check(result["scaling"] == {"row": [0]*6, "rhs": [0]*3})
    cost = result["metrics"]
    _check(cost["factors"] == 1 and 0 < cost["work"] <= 65536 and 0 < cost["peak_bits"] <= 12288)
    answer = result["answer"]
    _check(answer["rank"] == 6 and answer["basis"] == [] and answer["free"] == [])
    minor = answer["minor"]
    perm = minor["rows"]
    _check(sorted(perm) == minor["cols"] == list(range(6)))
    inversions = sum(u > v for j, u in enumerate(perm) for v in perm[j+1:])
    _check(minor["det"] == [hex((-1)**inversions * _DET), "0x1"])
    records = []
    for i, (name, col) in enumerate(zip(_ORDER, answer["columns"], strict=True)):
        x = [1]*6 if i < 2 else [3, -2, 1, 1, 1, 1]
        _check(col == {"status": "UNIQUE", "x": [[hex(v), "0x1"] for v in x]})
        b = [r[i] for r in rhs]
        _check([sum(a*v for a, v in zip(r, x, strict=True)) for r in gram] == b)
        identity, energy = _RESPONSES[i]
        _check(_enrolled(i, identity, energy))
        sse = energy - sum(a*v for a, v in zip(x, b, strict=True))
        records.append(_record(name, col["status"] + ".SSE" + str(sse),
                               [_PINS[i], identity, energy, x, sse, _DET]))
    return records


def run():
    """Solve the sealed 6 by 6 normal system once and audit three RHS slots."""
    from asc.exact_factor import solve_wire

    wire, gram, rhs = _prepare()
    raw = solve_wire(wire, _REQUEST, rhs_pins=_PINS)
    result = json.loads(raw)
    _check(raw == _encode(result))
    records = _verify(result, gram, rhs)
    accepted = [_enrolled(i, *_RESPONSES[j]) for i in range(3) for j in range(3) if i != j]
    accepted += [_enrolled(i, _RESPONSES[i][0], _RESPONSES[1-i][1]) for i in range(2)]
    _check(len(accepted) == 8 and not any(accepted))
    records.append(_record("regression-binding", "REFUSED", [_RESPONSES, accepted]))
    bad = (_PINS[1], _PINS[0], _PINS[2])
    rejection = json.loads(solve_wire(wire, _REQUEST, rhs_pins=bad))
    _check(rejection["input"] == _REQUEST and rejection["policy"] == ["RHS_PIN", None]
           and rejection["metrics"]["factors"] == 0 and "answer" not in rejection)
    records.append(_record("rhs-substitution", "REFUSED", [bad, rejection["policy"]]))
    return records
