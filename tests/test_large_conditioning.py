"""R44 developer unit controls. Synthetic anchors here give no execution authority."""
import hashlib
import json
import unittest
from unittest.mock import patch

from asc import large_kernel as kernel
from asc.large_event import propose, restore
from asc.large_wire import decode


ZERO = "0000000000000000"
NEG_ZERO = "8000000000000000"
ONE = "3ff0000000000000"
TWO = "4000000000000000"
SOURCE = "1" * 64


def raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(value):
    return hashlib.sha256(raw(value)).hexdigest()


def diagonal(size, value):
    return [[value if i == j else ZERO for j in range(size)] for i in range(size)]


def request(size, values, df=None):
    names = list("ABCDEFG"[:size])
    parent = dict(coordinates=names, units="1", family="GAUSSIAN" if df is None else "STUDENT_T",
                  df=df, location=[ZERO] * size, scatter=diagonal(size, ONE))
    observations = [dict(coordinate=x, value=v)
                    for x, v in zip(names[-len(values):], values, strict=True)]
    return dict(schema="ASC-LARGE-REQUEST-1", parent=parent, observations=observations)


def proposal(q):
    return propose(raw(q), SOURCE, digest(q), SOURCE)


class LargeDeveloperTests(unittest.TestCase):
    def test_gaussian_shapes_and_exact_solves(self):
        for n in (5, 6):
            for values in ([ONE, TWO], [ONE, TWO, ONE]):
                with self.subTest(size=n, count=len(values)):
                    q = request(n, values)
                    result = proposal(q)
                    p = n - len(values)
                    self.assertEqual(result["status"], "OK")
                    self.assertEqual(result["terminal"]["words"], {
                        "coordinates": list("ABCD"[:p]), "df": None,
                        "location": [ZERO] * p, "scatter": diagonal(p, ONE),
                        "schur": diagonal(p, ONE), "covariance": diagonal(p, ONE)})
                    self.assertEqual(result["direct"]["delta"], ["0x5" if len(values) == 2 else "0x6", "0x1"])
                    self.assertEqual(result["residuals"], [{"exact": ["0x0", "0x1"]}] * (p + 1))
                    self.assertEqual(result["direct"]["solves"],
                                     [[[hex(x), "0x1"]] + [["0x0", "0x1"]] * p
                                      for x in (1, 2, 1)[:len(values)]])

    def test_distinct_covariance_roundings(self):
        # Three observations with squared norm six. df 2 becomes 5.
        # Exact scale is 8/5, exact covariance 8/3 on the identity.
        result = proposal(request(6, [ONE, TWO, ONE], df=2))
        self.assertEqual(result["status"], "OK")
        direct = result["direct"]
        self.assertEqual(direct["exact"]["df"], 5)
        self.assertEqual(direct["exact"]["scatter"][0][0], ["0x8", "0x5"])
        self.assertEqual(direct["exact"]["covariance"][0][0], ["0x8", "0x3"])
        self.assertEqual(direct["words"]["scatter"], diagonal(3, "3ff999999999999a"))
        self.assertEqual(direct["exact_covariance_one_round"], diagonal(3, "4005555555555555"))
        self.assertEqual(direct["words"]["covariance"], diagonal(3, "4005555555555556"))

    def test_set_and_ordered_history(self):
        q = request(5, [ONE, NEG_ZERO])
        original = proposal(q)["event"]
        q["observations"].reverse()
        reverse = proposal(q)["event"]
        q["observations"][0]["value"] = ZERO
        unsigned = proposal(q)["event"]
        for key in ("observation_set_id", "law", "terminal"):
            self.assertEqual(original[key], reverse[key])
            self.assertEqual(reverse[key], unsigned[key])
        for key in ("history", "request"):
            self.assertEqual(len({original[key], reverse[key], unsigned[key]}), 3)

    def test_registered_guard_priority(self):
        q = request(5, [ONE, TWO])
        first, second = q["observations"]
        first["coordinate"] = second["coordinate"] = "absent"
        self.assertEqual(proposal(q)["guard"], "OBSERVATION_DUPLICATE")
        first["value"] = None
        self.assertEqual(proposal(q)["guard"], "WORD")
        second["coordinate"] = []
        self.assertEqual(proposal(q)["guard"], "SCHEMA")
        q["observations"].extend([first, second])
        self.assertEqual(proposal(q)["guard"], "OBSERVATION_COUNT")
        self.assertEqual(propose(b"{}\n", SOURCE, "0" * 64, "0" * 64)["guard"], "SOURCE_PIN")
        self.assertEqual(propose(b"{}\n", SOURCE, "0" * 64, SOURCE)["guard"], "REQUEST_PIN")
        self.assertEqual(propose(b" " * 16385, None, None, None)["guard"], "SIZE")

    def test_dimension_and_df_limits(self):
        for n in (4, 7):
            self.assertEqual(proposal(request(n, [ONE] * 2))["guard"], "DIMENSION")
        q = request(5, [ONE] * 3, df=997)
        self.assertEqual(proposal(q)["terminal"]["words"]["df"], 1000)
        for invalid in (998, True, 3.0):
            q["parent"]["df"] = invalid
            self.assertEqual(proposal(q)["guard"], "DF")
        q["schema"] = "ASC-BLOCK-REQUEST-1"
        self.assertEqual(proposal(q)["guard"], "DIMENSION")

    def test_prematerialization_limits(self):
        self.assertEqual(decode(raw([0] * 9)), [0] * 9)
        for frame, guard in ((b" " * 16385, "SIZE"), (b"[" * 9 + b"]" * 9, "DEPTH"),
                             (raw([0] * 10), "ARRAY_LIMIT"), (b'{"a":1,"a":2}', "DUPLICATE_KEY"),
                             (b"\xff", "ASCII"), (b"1e999", "NUMBER"), (b"00", "JSON"),
                             (b"12345", "NUMBER_LIMIT"), (b"{} ", "CANONICAL")):
            with self.subTest(guard=guard), self.assertRaisesRegex(ValueError, "^" + guard + "$"):
                decode(frame)


class DetachedReadbackTests(unittest.TestCase):
    def setUp(self):
        # All frames built here derive from an analytical Gaussian example,
        # independent of the producer. Invocation and comparison IDs are mocks.
        q = request(5, [ONE, TWO])
        matrix = diagonal(3, ONE)
        words = dict(coordinates=list("ABC"), df=None, location=[ZERO] * 3,
                     schur=matrix, scatter=matrix, covariance=matrix)
        terminal = dict(schema="ASC-LARGE-TERMINAL-1", words=words)
        zero, one = ["0x0", "0x1"], ["0x1", "0x1"]
        exact = [[one if i == j else zero for i in range(3)] for j in range(3)]
        event = dict(schema="ASC-LARGE-EVENT-2", root=digest(q["parent"]), source=SOURCE,
                     request=digest(q), terminal=digest(terminal), observations=q["observations"],
                     observation_set_id=digest(["ASC-LARGE-OBS-SET-2", q["observations"]]),
                     law=digest(["ASC-LARGE-LAW-1", "GAUSSIAN", None, list("ABC"), [zero]*3, exact]))
        event["history"] = digest(["ASC-LARGE-DIRECT-2", event])
        plan = dict(index=0, request=digest(q), authorized=digest(q), source=SOURCE,
                    runtime="2" * 64, alter_source=False)
        receipt = dict(schema="ASC-LARGE-RECEIPT-2", plan=digest(plan), launch="3" * 64,
                       source=SOURCE, compare="4" * 64, row="5" * 64, history=event["history"],
                       event=digest(event), terminal=digest(terminal))
        self.args = dict(raw_request=raw(q), raw_terminal=raw(terminal), raw_event=raw(event),
                         trusted_plan=raw(plan), trusted_receipt=raw(receipt),
                         expected_head=digest(receipt))

    def test_verified_terminal_and_event(self):
        row = proposal(json.loads(self.args["raw_request"]))
        self.assertEqual(raw(row["event"]), self.args["raw_event"])
        self.assertEqual(raw(row["terminal"]), self.args["raw_terminal"])
        self.assertEqual(raw(restore(**self.args)), self.args["raw_terminal"])

    def test_detached_bindings(self):
        wrong_receipt = dict(json.loads(self.args["trusted_receipt"]), launch="6" * 64)
        wrong_plan = dict(json.loads(self.args["trusted_plan"]), runtime="7" * 64)
        for field, value, guard in (
                ("trusted_plan", None, "ANCHOR"), ("trusted_receipt", None, "ANCHOR"),
                ("expected_head", None, "HEAD"), ("expected_head", "0" * 64, "HEAD"),
                ("trusted_receipt", raw(wrong_receipt), "HEAD"),
                ("trusted_plan", raw(wrong_plan), "PLAN"),
                ("raw_request", raw(request(5, [TWO, ONE])), "REQUEST_PIN"),
                ("raw_terminal", b"{}", "TERMINAL"), ("raw_event", b"{}", "EVENT")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "^" + guard + "$"):
                restore(**dict(self.args, **{field: value}))


class ResourceAndInvariantTests(unittest.TestCase):
    def test_integer_and_work_boundaries(self):
        meter = kernel._Meter()
        meter(2**65536 - 1)
        self.assertEqual(meter.max_bits, 65536)
        with self.assertRaisesRegex(kernel.BlockRefusal, "^RESOURCE$"):
            meter(-(2**65536))
        meter = kernel._Meter()
        for _ in range(65536 - meter.work):
            meter(0)
        self.assertEqual(meter.work, 65536)
        with self.assertRaisesRegex(kernel.BlockRefusal, "^RESOURCE$"):
            meter(0)

    def test_resource_refusal_has_no_terminal(self):
        meter = kernel._Meter()
        fill = "x" * (524288 - len(raw(meter.finish(data=""))))
        self.assertEqual(meter.finish(data=fill)["data"], fill)
        with self.assertRaisesRegex(kernel.BlockRefusal, "^RESOURCE$"):
            meter.finish(data=fill + "x")
        with patch.object(kernel, "_WORK", 1):
            out = proposal(request(6, [ONE, TWO]))
            self.assertEqual(out["status"], "REFUSED")
            self.assertEqual((out["category"], out["guard"]), ("RESOURCE", "RESOURCE"))
            self.assertEqual(set(out), {"status", "category", "guard", "meter"})

    def test_exact_division_and_substitution_invariants(self):
        meter = kernel._Meter()
        with self.assertRaisesRegex(ArithmeticError, "remainder"):
            kernel._divide(meter, 7, 3)
        with self.assertRaisesRegex(ArithmeticError, "Residual"):
            kernel._substitute(meter, [[1]], [[1, 3]], 1, [[2]])

    def test_rounding_guards(self):
        meter = kernel._Meter()
        self.assertEqual(kernel._word(meter, 0, 1), ZERO)
        self.assertEqual(kernel._word(meter, 3, 2**1075), "0000000000000002")
        self.assertEqual(kernel._word(meter, 2**53 + 1, 2**53), ONE)
        for n, d in ((1, 2**1075), (-1, 2**1075), (2**1024 - 2**970, 1)):
            with self.assertRaisesRegex(kernel.BlockRefusal, "^UNREPRESENTABLE$"):
                kernel._word(meter, n, d)
