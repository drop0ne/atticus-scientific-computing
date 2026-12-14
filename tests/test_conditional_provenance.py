"""R42 sidecar safety regressions against the detached A01 static vectors."""
import hashlib
import json
from pathlib import Path
import unittest

from asc.conditional_provenance import capture, extend, verify
from asc.conditional_wire import decode, real, word
from asc.elliptical import condition_law, make_law


def _encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _root(df=None, x=0.0):
    return make_law(["X", "Y", "Z"], [x, 0.0, 0.0],
                    [[1, .5, -.25], [.5, 1, 0], [-.25, 0, 1]], df)


class ConditionalProvenance(unittest.TestCase):
    def setUp(self):
        data = (Path(__file__).resolve().parents[1] / "research/r42_a01/examples.json").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "870aae7e6c042cf62efbd49e85da4e990eae9f90ba1038b33b9b91f8ad780c10")
        self.examples = json.loads(data)
        example = self.examples["G-DYADIC/YZ"]
        self.record = example["sidecar"]
        self.raw = _encode(self.record)
        self.source = self.record["source"].copy()
        self.anchor = example["anchor"]
        self.parent = condition_law(_root(), "Y", 1.0)
        self.terminal = condition_law(self.parent, "Z", -1.0)

    def test_proposals_match_registered_bytes_and_restore(self):
        for key, example in self.examples.items():
            with self.subTest(vector=key):
                order = key.split("/")[1]
                observations = [(name, 1.0 if name == "Y" else -1.0) for name in order]
                root = _root(6 if key.startswith("T-") else None)
                raw = capture(root, observations, self.source)
                self.assertEqual(raw, _encode(example["sidecar"]))
                child = condition_law(condition_law(root, *observations[0]), *observations[1])
                restored = verify(raw, example["anchor"], self.source, child)
                self.assertEqual(_encode(restored), _encode(child))

    def test_wire_limits_before_object_validation(self):
        for raw, guard in (
            (b" " * 16385, "byte length"),
            (b" " * 16384, "Malformed"),
            (b"[" * 9 + b"]" * 9, "nesting"),
            (b"[" * 8 + b"]" * 8, "sidecar fields"),
            (self.raw.replace(b'"df":null', b'"df":null,"df":null', 1), "Duplicate"),
            (self.raw + b"\n", "Noncanonical"),
        ):
            with self.subTest(guard=guard), self.assertRaisesRegex(ValueError, guard):
                decode(raw)

    def test_refuse_number_tokens_and_nonfinite_words(self):
        for token in (b"1e0", b"1.0", b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "JSON number"):
                decode(self.raw.replace(b'"df":null', b'"df":' + token, 1))
        for token in ("7ff0000000000000", "fff0000000000000", "7ff8000000000000"):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "Nonfinite"):
                real(token)

    def test_missing_external_evidence(self):
        for anchor, source in ((None, self.source), (self.anchor, None)):
            with self.subTest(missing_anchor=anchor is None), self.assertRaisesRegex(ValueError, "UNTRUSTED"):
                verify(self.raw, anchor, source, self.terminal)

    def test_corrupt_history_and_terminal_refused_at_their_own_guards(self):
        self.record["steps"][1]["prior_history_id"] = self.record["root"]["history_id"]
        with self.assertRaisesRegex(ValueError, "PRIOR_HISTORY"):
            verify(_encode(self.record), self.anchor, self.source, self.terminal)
        with self.assertRaisesRegex(ValueError, "TERMINAL_DESCRIPTOR"):
            verify(self.raw, self.anchor, self.source, dict(self.terminal, conditioning=None))

    def test_signed_zero_preserved_outside_mathematical_projection(self):
        raw = capture(_root(x=-0.0), [("Y", 1.0), ("Z", -1.0)], self.source)
        root = decode(raw)["root"]
        self.assertEqual(root["law"]["location"][0], "8000000000000000")
        self.assertEqual(word(real("8000000000000000")), "8000000000000000")
        self.assertEqual(root["law_id"], self.anchor["root_law_id"])
        self.assertNotEqual(root["descriptor_id"], self.anchor["root_descriptor_id"])
        with self.assertRaisesRegex(ValueError, "ROOT_BINDING"):
            verify(raw, self.anchor, self.source, self.terminal)

    def test_conflict_and_failed_extension_preserve_verified_prefix(self):
        # Derive a test prefix only from the pinned example, never a proposal.
        raw = _encode(dict(self.record, steps=self.record["steps"][:1]))
        prefix = dict(self.anchor, observations=self.anchor["observations"][:1],
                      sidecar_sha256=hashlib.sha256(raw).hexdigest())
        args = [self.parent, prefix, self.anchor, self.source]
        before = _encode(args)
        for field, guard in (("root_descriptor_id", "CONFLICT"), ("sidecar_sha256", "SIDECAR_DIGEST")):
            target = dict(self.anchor, **{field: "0" * 64})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, guard):
                extend(raw, self.parent, prefix, target, self.source, ("Z", -1.0))
            self.assertEqual(_encode(args), before)
        result, child = extend(raw, self.parent, prefix, self.anchor, self.source, ("Z", -1.0))
        self.assertEqual(result, self.raw)
        self.assertEqual(_encode(child), _encode(self.terminal))
