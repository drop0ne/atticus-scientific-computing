"""Non-executing registry and scalar-evidence contract tests."""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError, decode_request
from asc.registry import (
    discover_proposals, preview_candidate_request, read_proposals,
    validate_catalog, validate_preview_result,
)
from asc.evidence import validate_check

def integer(n):
    return {"type": "integer", "value": str(n)}

def rational(n, d):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}

def request():
    return {"schema_version": "0.1", "request_id": "fixture-001",
            "capability_id": "math.rational.add", "capability_revision": "1",
            "arguments": {"a": integer(2), "b": rational(1, 3)},
            "precision": {"mode": "exact"}, "assumptions": ["exact arithmetic"],
            "limits": {"wall_time_ms": 1000, "memory_bytes": 67108864}}

def payload(obj):
    return json.dumps(obj).encode("utf-8")

def ref(name):
    return {"source_id": name, "edition": "synthetic fixture v1",
            "sha256": hashlib.sha256(name.encode("utf-8")).hexdigest()}

def check(dimension="mathematical"):
    return {"schema_version": "0.1", "check_id": "fixture.scalar.1", "revision": "1",
            "dimension": dimension, "status": "PASS", "applicability": "APPLICABLE",
            "target": "synthetic scalar", "regime": "synthetic dimensionless fixture",
            "assumptions": ["Values supplied by the fixture, not measured data."],
            "reference": ref("synthetic-reference"), "method": "absolute scalar comparison",
            "backend": "fixture only", "precision": "exact encoded values",
            "comparison": {"criterion": "ABSOLUTE_DIFFERENCE_LE_TOLERANCE",
                           "expected": rational(1, 2), "observed": rational(1, 2),
                           "absolute_tolerance": integer(0), "uncertainty": integer(0),
                           "unit": "dimensionless", "tolerance_rationale": "exact fixture equality"},
            "evidence": [ref("synthetic-observation")], "reason": "Synthetic example",
            "limitations": ["Not evidence of real scientific execution."]}

class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.catalog = read_proposals()

    def test_discovery_is_detached_nonexecuting(self):
        items = discover_proposals(self.catalog)
        self.assertEqual(len(items), 4)
        self.assertTrue(all(x["status"] == "PROPOSED" and x["execution_enabled"] is False for x in items))
        items[0]["status"] = "APPROVED"
        self.assertEqual(validate_catalog(self.catalog), 4)

    def test_proposal_cannot_be_promoted(self):
        self.catalog["proposals"][0]["execution_enabled"] = True
        with self.assertRaises(ContractError):
            validate_catalog(self.catalog)

    def test_duplicate_revision(self):
        self.catalog["proposals"].append(copy.deepcopy(self.catalog["proposals"][0]))
        with self.assertRaises(ContractError):
            validate_catalog(self.catalog)

    def test_unknown_profile(self):
        with self.assertRaises(ContractError):
            validate_catalog(self.catalog, {"different-profile"})

    def test_proposed_request_unavailable(self):
        result = preview_candidate_request(payload(request()), self.catalog)
        self.assertEqual(result["error"]["code"], "CAPABILITY_NOT_APPROVED")
        self.assertIsNone(result["output"])
        self.assertEqual(set(result["checks"].values()), {"NOT_RUN"})

    def test_unknown_capability_and_revision(self):
        obj = request()
        obj["capability_revision"] = "2"
        self.assertEqual(preview_candidate_request(payload(obj), self.catalog)["error"]["code"], "CAPABILITY_REVISION_UNAVAILABLE")
        obj["capability_id"] = "unknown.capability"
        self.assertEqual(preview_candidate_request(payload(obj), self.catalog)["error"]["code"], "CAPABILITY_NOT_REGISTERED")

    def test_argument_names(self):
        obj = request()
        obj["arguments"]["c"] = integer(1)
        with self.assertRaises(ContractError):
            preview_candidate_request(payload(obj), self.catalog)

    def test_integer_only_gcd(self):
        obj = request()
        obj["capability_id"] = "math.integer.gcd"
        with self.assertRaises(ContractError):
            preview_candidate_request(payload(obj), self.catalog)

    def test_division_nonzero_guard(self):
        obj = request()
        obj["capability_id"] = "math.rational.divide"
        obj["arguments"]["b"] = integer(0)
        with self.assertRaises(ContractError):
            preview_candidate_request(payload(obj), self.catalog)

    def test_local_denial_cannot_execute(self):
        result = preview_candidate_request(payload(request()), self.catalog, policy_denied=True)
        self.assertEqual(result["execution_status"], "DENIED")
        self.assertEqual(result["error"]["code"], "DENIED_BY_POLICY")
        self.assertIsNone(result["output"])

    def test_preview_cannot_assert_success_or_pass(self):
        req = decode_request(payload(request()))
        original = preview_candidate_request(payload(req), self.catalog)
        for key, value in (("execution_status", "SUCCESS"), ("output", integer(1)),
                           ("checks", {**original["checks"], "mathematical": "PASS"}),
                           ("request_id", "different"), ("evidence", [ref("fake")])):
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_preview_result({**original, key: value}, req)

class EvidenceTests(unittest.TestCase):
    def test_exact_pass_fixture_all_dimensions(self):
        for dimension in ("mathematical", "numerical", "physical", "empirical"):
            with self.subTest(dimension=dimension):
                self.assertEqual(validate_check(check(dimension))["status"], "PASS")

    def test_fail_and_inclusive_tolerance(self):
        item = check("numerical")
        item["comparison"]["observed"] = rational(3, 4)
        item["status"] = "FAIL"
        self.assertEqual(validate_check(item)["status"], "FAIL")
        item["comparison"]["absolute_tolerance"] = rational(1, 4)
        item["status"] = "PASS"
        self.assertEqual(validate_check(item)["status"], "PASS")

    def test_false_pass_rejected(self):
        item = check()
        item["comparison"]["observed"] = integer(2)
        with self.assertRaises(ContractError):
            validate_check(item)

    def test_missing_conclusive_evidence(self):
        for key, value in (("reference", None), ("evidence", []), ("method", None),
                           ("precision", None), ("assumptions", []), ("applicability", "UNKNOWN")):
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_check({**check(), key: value})

    def test_negative_tolerance_or_uncertainty(self):
        for key in ("absolute_tolerance", "uncertainty"):
            item = check()
            item["comparison"][key] = integer(-1)
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_check(item)

    def test_unknown_not_run_and_not_applicable(self):
        for status, applicability in (("UNKNOWN", "UNKNOWN"), ("NOT_RUN", "APPLICABLE"),
                                      ("NOT_APPLICABLE", "NOT_APPLICABLE")):
            item = check("physical")
            item.update(status=status, applicability=applicability, comparison=None,
                        reference=None, method=None, backend=None, precision=None, evidence=[])
            self.assertEqual(validate_check(item)["status"], status)

    def test_nonconclusive_comparison_rejected(self):
        item = check()
        item.update(status="NOT_RUN")
        with self.assertRaises(ContractError):
            validate_check(item)

    def test_reference_identity_and_applicability(self):
        item = check()
        item["reference"]["sha256"] = "latest"
        with self.assertRaises(ContractError):
            validate_check(item)
        item = check()
        item.update(status="UNKNOWN", applicability="NOT_APPLICABLE", comparison=None)
        with self.assertRaises(ContractError):
            validate_check(item)
