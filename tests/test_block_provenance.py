"""Deterministic smoke tests for developer-only block wires.

The inline example is a synthetic unit Gaussian. Its test-only anchors are
computed separately from the producer and confer no execution authority.
"""
import hashlib
import json
import unittest

from asc.block_provenance import produce_block, restore_block
from asc.block_wire import decode


def raw(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def identity(value):
    return hashlib.sha256(raw(value)).hexdigest()


ZERO = "0000000000000000"
NEG_ZERO = "8000000000000000"
ONE = "3ff0000000000000"
SOURCE = "1" * 64


class BlockProvenance(unittest.TestCase):
    def setUp(self):
        self.parent = dict(coordinates=["A", "B", "C"], units="1", family="GAUSSIAN",
                           df=None, location=[ZERO] * 3,
                           scatter=[[ONE if i == j else ZERO for j in range(3)] for i in range(3)])
        self.obs = [dict(coordinate="C", value=NEG_ZERO), dict(coordinate="B", value=ONE)]
        self.request = dict(schema="ASC-BLOCK-REQUEST-1", observations=self.obs,
                            parent=self.parent)
        self.words = dict(coordinates=["A"], df=None, location=[ZERO], schur=[[ONE]],
                          scatter=[[ONE]], covariance=[[ONE]])
        child = dict(coordinates=["A"], df=None, location=[ZERO], scatter=[[ONE]],
                     units="1", family="GAUSSIAN")
        root = identity(["ASC-LAW-1", self.parent])
        self.event = dict(schema="ASC-BLOCK-PROVENANCE-1", kind="SIMULTANEOUS_BLOCK",
                          root_law_id=root, parent_law_id=root,
                          root_descriptor_id=identity(self.parent),
                          parent_descriptor_id=identity(self.parent),
                          request_id=identity(self.request), source_sha256=SOURCE,
                          law_id=identity(["ASC-LAW-1", child]), descriptor_id=identity(self.words),
                          observations=self.obs,
                          observation_set_id=identity(["ASC-OBS-SET-1", self.obs[::-1]]))
        self.event["history_id"] = identity(["ASC-BLOCK-HISTORY-1", self.event])
        self.plan = dict(schema="ASC-BLOCK-PLAN-1", kind="SIMULTANEOUS_BLOCK", depth=1,
                         root_descriptor_id=identity(self.parent), request_id=identity(self.request),
                         schedule_id=identity(self.obs), source_sha256=SOURCE, runtime_sha256="2"*64)
        self.receipt = dict(schema="ASC-BLOCK-RECEIPT-1", plan_id=identity(self.plan),
                            invocation_id="3"*64, comparison_id="4"*64, source_sha256=SOURCE,
                            runtime_sha256="2"*64, descriptor_id=identity(self.words),
                            history_id=self.event["history_id"], event_id=identity(self.event))
        self.args = dict(raw_request=raw(self.request), raw_result=raw(self.words),
                         raw_event=raw(self.event), trusted_plan=raw(self.plan),
                         trusted_receipt=raw(self.receipt), expected_head=identity(self.receipt))

    def proposal(self):
        return produce_block(raw(self.request), SOURCE, request_pin=identity(self.request),
                             source_pin=SOURCE)

    def test_terminal_and_full_event(self):
        result = self.proposal()
        self.assertEqual(result["status"], "OK")
        self.assertEqual(raw(result["event"]), self.args["raw_event"])
        self.assertEqual(raw(result["direct"]["words"]), self.args["raw_result"])
        self.assertEqual(raw(restore_block(**self.args)), self.args["raw_result"])

    def test_refuse_frame_before_materialization(self):
        for frame, code in (
                (bytearray(), "TYPE"), (b" " * 16385, "SIZE"), (b" " * 16384, "JSON"),
                (b"[" * 9 + b"]" * 9, "DEPTH"), (b"[1,2,3,4,5,6]", "ARRAY_LIMIT"),
                (b'{"x":1,"\\u0078":2}', "DUPLICATE_KEY"), (b"[}", "JSON"),
                (b"1" * 5000, "NUMBER_LIMIT"), (b"1e999", "NUMBER"), (b"NaN", "NUMBER"),
                (b"{}\n", "CANONICAL"), (b"\xff", "ASCII")):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, "^" + code + "$"):
                decode(frame)
        self.assertEqual(decode(raw(['"[[[[[[[[[', '\\}}}}}}}}}'])), ['"[[[[[[[[[', '\\}}}}}}}}}'])

    def test_signed_zeros_and_order(self):
        initial = self.proposal()["event"]
        self.obs.reverse()
        reverse = self.proposal()["event"]
        self.assertEqual(initial["observation_set_id"], reverse["observation_set_id"])
        self.assertNotEqual(initial["request_id"], reverse["request_id"])
        self.obs[1]["value"] = ZERO
        changed = self.proposal()["event"]
        self.assertNotEqual(reverse["observation_set_id"], changed["observation_set_id"])
        self.assertEqual(reverse["law_id"], changed["law_id"])
        self.parent["location"][0] = NEG_ZERO
        signed = self.proposal()["event"]
        self.assertEqual(changed["root_law_id"], signed["root_law_id"])
        self.assertNotEqual(changed["root_descriptor_id"], signed["root_descriptor_id"])

    def test_trust_and_domain_refusals(self):
        bad = produce_block(raw(self.request), SOURCE, source_pin="0"*64, request_pin="0"*64)
        self.assertEqual(bad, dict(status="REFUSED", category="TRUST", guard="SOURCE_PIN"))
        self.parent.update(family="STUDENT_T")
        for invalid in (0, 1.0, 2.5, True, 999, "4"):
            self.parent["df"] = invalid
            response = self.proposal()
            self.assertEqual((response["guard"], response["category"]), ("DF", "DOMAIN"))

    def test_detached_head_and_terminal_guards(self):
        for field, value, code in (
                ("trusted_plan", None, "ANCHOR"), ("trusted_receipt", None, "ANCHOR"),
                ("expected_head", None, "HEAD"), ("expected_head", "0"*64, "HEAD"),
                ("trusted_receipt", raw(dict(self.receipt, invocation_id="1"*64)), "HEAD"),
                ("trusted_plan", raw(dict(self.plan, depth=2)), "SCOPE"),
                ("raw_event", raw(dict(self.event, kind="SEQUENTIAL")), "KIND"),
                ("raw_result", raw(dict(self.words, location=[NEG_ZERO])), "TERMINAL"),
                ("raw_event", raw(dict(self.event, history_id="5"*64)), "EVENT"),
                ("raw_request", raw(dict(self.request, observations=self.obs[::-1])), "REQUEST_PIN")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "^" + code + "$"):
                restore_block(**dict(self.args, **{field: value}))
