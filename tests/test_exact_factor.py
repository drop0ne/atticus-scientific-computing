"""Structural, enrollment and fault controls for the R45 internal factor.

Small explicit examples supplement the blind, independent qualification.
These implementation-level tests are deliberately outside its producer.
"""
from hashlib import sha256
import json
import pickle
import unittest
from unittest.mock import patch

from asc import exact_factor as ef


def _frame(x):
    return json.dumps(x, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def _prepare(a, b):
    wire = _frame({"A": a, "B": b})
    key = sha256(wire).hexdigest()
    pins = tuple(sha256(_frame(["ASC-DYADIC-RHS-1", key, j, col])).hexdigest()
                 for j, col in enumerate(zip(*b)))
    return wire, key, pins


_ZERO, _ONE, _TWO, _HALF, _EIGHTH = (0, 0), (1, 0), (2, 0), (1, 1), (1, 3)
_I = ((_ONE, _ZERO), (_ZERO, _ONE))
_SAME = ((_ONE, _ONE), (_TWO, _TWO))
_SKIP = ((_ZERO, _ZERO), (_ZERO, _ONE))
_MIXED = ((_ZERO, _ONE), (_ONE, _ZERO))


def _rat(x, d=1):
    return [hex(x), hex(d)]


def _run(a, b, mode="row-share"):
    wire, key, pins = _prepare(a, b)
    return ef.solve_wire(wire, key, rhs_pins=pins, mode=mode)


def _session(a, b):
    m = ef._Meter()
    _, q = ef._enroll(*_prepare(a, b), "row")
    scaled, rhs, grid, rhs_grid = ef._scale(m, q)
    return m, ef._Session(q, scaled, rhs), grid, rhs_grid


class ExactFactorTests(unittest.TestCase):
    def test_skip_swap_affine_and_contradiction(self):
        ans = json.loads(_run(_SKIP, _MIXED))["answer"]
        self.assertEqual(ans, {
            "rank": 1, "free": [0], "basis": [[_rat(1), _rat(0)]],
            "minor": {"rows": [1], "cols": [1], "det": _rat(1)},
            "columns": [{"status": "AFFINE", "x": [_rat(0), _rat(1)]},
                        {"status": "INCONSISTENT", "y": [_rat(1), _rat(0)]}]
        })

    def test_rank_zero_and_positive_witness_shift(self):
        a = ((_ZERO, _ZERO), (_ZERO, _ZERO))
        b = ((_ZERO, _EIGHTH), (_ZERO, _ZERO))
        ans = json.loads(_run(a, b))["answer"]
        self.assertEqual(ans["minor"], {"rows": [], "cols": [], "det": _rat(1)})
        self.assertEqual(ans["basis"], [[_rat(1), _rat(0)], [_rat(0), _rat(1)]])
        self.assertEqual(ans["columns"], [
            {"status": "AFFINE", "x": [_rat(0), _rat(0)]},
            {"status": "INCONSISTENT", "y": [_rat(8), _rat(0)]}])

    def test_reversal_and_distinct_strategies(self):
        a = ((_HALF, _ZERO), (_ZERO, _TWO))
        b = ((_EIGHTH, _ONE), (_HALF, _TWO))
        outputs = {}
        for mode, count in (("row-share", 1), ("matrix-share", 1), ("row-repeat", 2)):
            raw = _run(a, b, mode)
            response = outputs[mode] = json.loads(raw)
            self.assertEqual(raw, _frame(response))
            self.assertEqual(raw, _run(a, b, mode))
            self.assertEqual(response["answer"]["minor"]["det"], _rat(1))
            self.assertEqual(response["answer"]["columns"], [
                {"status": "UNIQUE", "x": [_rat(1, 4), _rat(1, 4)]},
                {"status": "UNIQUE", "x": [_rat(2), _rat(1)]}])
            metrics = response["metrics"]
            self.assertEqual(metrics["factors"], count)
            self.assertEqual(metrics["work"], sum(metrics["stages"].values()))
        row = outputs["row-share"]
        self.assertEqual(row["scaling"], {"row": [1, 0], "rhs": [2, 0]})
        self.assertEqual(outputs["matrix-share"]["scaling"], {"row": [1, 1], "rhs": [2, 0]})
        self.assertNotEqual(row["binding"], outputs["matrix-share"]["binding"])
        self.assertEqual(row["binding"], outputs["row-repeat"]["binding"])

    def test_independent_enrollment_including_repeated_columns(self):
        wire, digest, pins = _prepare(_I, _SAME)
        self.assertNotEqual(pins[0], pins[1])
        for key, enrolled, wanted in (
                ("0"*64, pins, "AUTH"),
                (digest, pins[::-1], "RHS_PIN"),
                (digest, (pins[0], pins[0]), "RHS_PIN"),
                (digest, list(pins), "RHS_PIN"),
                (digest, (), "RHS_PIN")):
            out = json.loads(ef.solve_wire(wire, key, rhs_pins=enrolled))
            self.assertEqual(out["policy"], [wanted, None])
            self.assertEqual(out["metrics"]["work"], 0)
            self.assertNotIn("answer", out)

    def test_immutable_factor_and_expiration(self):
        m, session, _, _ = _session(_I, _SAME)
        f = session.issue(m)
        col = session.rhs[0]
        with self.assertRaises(AttributeError):
            f.rank = 0
        with self.assertRaises(TypeError):
            f.upper[0][0] = 1
        with self.assertRaises(TypeError):
            pickle.dumps(f)
        with self.assertRaisesRegex(ef._Refusal, "STALE_RHS"):
            session.apply(m, f, 0, session.rhs[1])
        with self.assertRaisesRegex(ef._Refusal, "STALE_FACTOR"):
            session.apply(m, f._replace(rank=0), 0, col)
        session.expire()
        with self.assertRaisesRegex(ef._Refusal, "STALE_FACTOR"):
            session.apply(m, f, 0, col)

    def test_no_cross_invocation_access_even_if_scaled_matrices_match(self):
        m, first, _, _ = _session(_I, _SAME)
        f = first.issue(m)
        half_i = ((_HALF, _ZERO), (_ZERO, _HALF))
        for a, b in ((_I, _SAME), (_I, _MIXED), (half_i, _SAME)):
            m2, second, _, _ = _session(a, b)
            other = second.issue(m2)
            self.assertEqual(f.upper, other.upper)
            self.assertEqual(f.binding == other.binding, a == _I and b == _SAME)
            with self.assertRaisesRegex(ef._Refusal, "STALE_FACTOR"):
                second.apply(m2, f, 0, second.rhs[0])

    def test_divisibility_and_zero_divisor(self):
        m = ef._Meter()
        with self.assertRaisesRegex(ef._Refusal, "INEXACT_DIVISION"):
            ef._update(m, 3, 2, 1, 1, 2)
        with self.assertRaisesRegex(ef._Refusal, "ZERO_DIVISOR"):
            ef._update(m, 3, 2, 1, 1, 0)
        self.assertEqual(m.divisions, 0)
        self.assertEqual(ef._update(m, 3, -2, 1, 2, -2), 4)
        self.assertEqual(m.divisions, 1)

    def test_rank_and_basis_faults(self):
        m, s, grid, rhs_grid = _session(_SKIP, _MIXED)
        f, results, basis = ef._solve(m, s.request, s.a, s.rhs, False)
        with self.assertRaisesRegex(ef._Refusal, "RANK"):
            ef._certificate(m, f._replace(rank=0), results, basis, grid, rhs_grid)
        for corrupt in ([], [basis[0]._replace(numerators=(0, 0))]):
            with self.assertRaisesRegex(ef._Refusal, "BASIS"):
                ef._certificate(m, f, results, corrupt, grid, rhs_grid)

    def test_solution_and_witness_faults(self):
        m, s, grid, rhs_grid = _session(_SKIP, _MIXED)
        f, results, basis = ef._solve(m, s.request, s.a, s.rhs, False)
        for j, altered, expected in ((0, (1, 1), "PARTICULAR"), (0, (0, 0), "RESIDUAL"),
                                     (1, (0, 1), "LEFT_NULL"), (1, (2, 0), "CONTRADICTION")):
            copy = results[:]
            copy[j] = copy[j]._replace(numerators=altered)
            with self.assertRaisesRegex(ef._Refusal, expected):
                ef._certificate(m, f, copy, basis, grid, rhs_grid)

    def test_meter_limits_are_inclusive(self):
        m = ef._Meter()
        self.assertEqual(m(1 << 12287).bit_length(), 12288)
        with self.assertRaisesRegex(ef._Refusal, "RESOURCE"):
            m(1 << 12288)
        m = ef._Meter()
        m.work = 65535
        m(0)
        with self.assertRaisesRegex(ef._Refusal, "RESOURCE"):
            m(0)

    def test_no_partial_answer_on_late_failure(self):
        wire, key, pins = _prepare(_I, _SAME)
        timing = []
        with patch.object(ef._Meter, "rational", side_effect=ef._Refusal("RESOURCE")):
            denied = ef.solve_wire(wire, key, rhs_pins=pins, timing=timing)
        with patch.object(ef, "_MAX_OUTPUT", 10):
            oversized = ef.solve_wire(wire, key, rhs_pins=pins, timing=timing)
        self.assertEqual(timing, [])
        for raw, expected in ((denied, "RESOURCE"), (oversized, "OUTPUT")):
            d = json.loads(raw)
            self.assertEqual(d["policy"], [expected, None])
            self.assertEqual(set(d), {"input", "policy", "metrics"})
            self.assertEqual(d["metrics"]["factors"], 1)
        ef.solve_wire(wire, key, rhs_pins=pins, timing=timing)
        self.assertEqual(len(timing), 1)
        self.assertGreaterEqual(timing[0], 0)

    def test_wire_guards_and_mode(self):
        wire, key, pins = _prepare(_I, _MIXED)
        for data, expected in (
                (wire + b"\n", "WIRE"), (b"[["*4000, "WIRE"), (b"["*16385, "BYTES"),
                (b'{"A":[],"A":[],"B":[]}', "WIRE"), (b"{}", "WIRE"),
                (b'{"A":[],"B":[]}', "ARRAY")):
            response = json.loads(ef.solve_wire(data, sha256(data).hexdigest(), rhs_pins=pins))
            self.assertEqual(response["policy"], [expected, None])
        bad = ef.solve_wire(wire, key, rhs_pins=pins, mode="fallback")
        self.assertEqual(json.loads(bad)["policy"], ["MODE", None])
