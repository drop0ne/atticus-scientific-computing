"""Finite propositional proof/counterexample fixtures, not real manuscript proofs."""
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.formal import formalization_digest, validate_boolean_fixture

def var(name):
    return {"op": "var", "name": name}

def const(value):
    return {"op": "const", "value": value}

def neg(arg):
    return {"op": "not", "arg": arg}

def binary(op, left, right):
    return {"op": op, "left": left, "right": right}

def ref(name):
    return {"source_id": name, "edition": "synthetic fixture v1",
            "sha256": hashlib.sha256(name.encode("ascii")).hexdigest()}

def fixture(premises, conclusion, status="PASS", witness=None):
    formalization = {"premises": premises, "conclusion": conclusion}
    return {"schema_version": "0.1", "record_scope": "SYNTHETIC_FIXTURE",
            "check_id": "fixture.boolean", "revision": "1", "status": status,
            "target": "synthetic proposition", "regime": "classical Boolean logic",
            "method": "exhaustive finite truth table",
            "assumptions": ["Explicit formal premises govern; no implicit axioms."],
            "reference": ref("formalization"), "evidence": [ref("synthetic")],
            "limitations": ["No manuscript translation or external checker verified."],
            "criterion": "FINITE_BOOLEAN_ENTAILMENT", "formalization": formalization,
            "formalization_sha256": formalization_digest(formalization), "witness": witness}

class FormalTests(unittest.TestCase):
    def test_modus_ponens(self):
        p, q = var("p"), var("q")
        result = validate_boolean_fixture(fixture([p, binary("implies", p, q)], q))
        self.assertEqual(result["assignments_examined"], 4)
        self.assertEqual(result["premise_models"], 1)
        self.assertEqual(result["counterexample_models"], 0)
        self.assertEqual(result["formal_outcome"], "NONVACUOUS_ENTAILMENT")
        self.assertTrue(result["entails_in_classical_boolean_semantics"])
        self.assertFalse(result["external_checker_verified"])
        self.assertFalse(result["manuscript_claim_equivalence_verified"])

    def test_tautology_no_premises(self):
        p = var("p")
        result = validate_boolean_fixture(fixture([], binary("or", p, neg(p))))
        self.assertEqual(result["premise_models"], 2)

    def test_counterexample_derived_and_witness_verified(self):
        p, q = var("p"), var("q")
        record = fixture([binary("implies", p, q), q], p, "FAIL",
                         {"p": False, "q": True})
        result = validate_boolean_fixture(record)
        self.assertEqual(result["counterexample"], {"p": False, "q": True})
        self.assertEqual(result["counterexample_models"], 1)
        self.assertTrue(result["submitted_witness_verified"])
        self.assertFalse(result["entails_in_classical_boolean_semantics"])

    def test_counterexample_without_supplied_witness(self):
        result = validate_boolean_fixture(fixture([], var("p"), "FAIL"))
        self.assertEqual(result["counterexample"], {"p": False})
        self.assertIsNone(result["submitted_witness_verified"])

    def test_invalid_counterexample(self):
        for witness in ({"p": True}, {"p": 0}, {}, {"p": False, "q": True}):
            with self.subTest(witness=witness), self.assertRaises(ContractError):
                validate_boolean_fixture(fixture([], var("p"), "FAIL", witness))

    def test_witness_must_satisfy_premises(self):
        with self.assertRaises(ContractError):
            validate_boolean_fixture(fixture([var("p")], var("q"), "FAIL",
                                             {"p": False, "q": False}))

    def test_inconsistent_premises_not_promoted(self):
        p = var("p")
        result = validate_boolean_fixture(fixture([p, neg(p)], const(False), "UNKNOWN"))
        self.assertEqual(result["formal_outcome"], "VACUOUS_ENTAILMENT")
        self.assertEqual(result["premise_models"], 0)
        self.assertTrue(result["entails_in_classical_boolean_semantics"])
        self.assertFalse(result["premises_satisfiable"])
        with self.assertRaises(ContractError):
            validate_boolean_fixture(fixture([p, neg(p)], const(False)))

    def test_constant_only_has_one_assignment(self):
        result = validate_boolean_fixture(fixture([], const(False), "FAIL", {}))
        self.assertEqual(result["assignments_examined"], 1)
        self.assertEqual(result["counterexample"], {})
        self.assertTrue(result["submitted_witness_verified"])

    def test_connective_truth_tables(self):
        for a in (False, True):
            for b in (False, True):
                expected = {"and": a and b, "or": a or b,
                            "implies": (not a) or b, "iff": a == b, "xor": a != b}
                for op, value in expected.items():
                    with self.subTest(a=a, b=b, op=op):
                        record = fixture([], binary(op, const(a), const(b)),
                                         "PASS" if value else "FAIL")
                        self.assertEqual(validate_boolean_fixture(record)["status"], record["status"])

    def test_eight_variable_boundary(self):
        premises = [var("v" + str(i)) for i in range(8)]
        result = validate_boolean_fixture(fixture(premises, var("v0")))
        self.assertEqual(result["assignments_examined"], 256)
        self.assertEqual(result["premise_models"], 1)
        with self.assertRaises(ContractError):
            fixture(premises, var("ninth"))

    def test_premise_count_depth_and_node_limits(self):
        with self.assertRaises(ContractError):
            fixture([const(True)] * 9, const(True))
        node = const(True)
        for _ in range(12):
            node = neg(node)
        with self.assertRaises(ContractError):
            fixture([], node)
        node = const(True)
        for _ in range(7):
            node = binary("and", node, node)
        with self.assertRaises(ContractError):
            fixture([], node)

    def test_no_executable_or_malformed_nodes(self):
        for node in ("p or q", {"op": "exec", "code": "anything"},
                     {"op": "var", "name": "../p"}, {"op": "const", "value": 1},
                     {"op": "var", "name": "p", "extra": True},
                     {"op": "and", "left": const(True)}):
            with self.subTest(node=node), self.assertRaises(ContractError):
                fixture([], node)

    def test_digest_binds_formalization(self):
        record = fixture([], const(True))
        record["formalization"]["conclusion"]["value"] = False
        with self.assertRaises(ContractError):
            validate_boolean_fixture(record)

    def test_digest_ignores_object_key_order(self):
        a = {"premises": [], "conclusion": {"op": "const", "value": True}}
        b = {"conclusion": {"value": True, "op": "const"}, "premises": []}
        self.assertEqual(formalization_digest(a), formalization_digest(b))

    def test_false_outcome_production_scope_and_missing_evidence(self):
        for key, value in (("status", "FAIL"), ("record_scope", "PRODUCTION"),
                           ("reference", None), ("evidence", []), ("assumptions", [])):
            record = fixture([], const(True))
            record[key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_boolean_fixture(record)
