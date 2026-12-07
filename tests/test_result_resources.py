"""Synthetic contract tests only: no scientific worker or sandbox is launched."""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.registry import read_proposals
from asc.resources import plan_resources, read_policy, validate_policy
from asc.results import decode_success_fixture, request_digest

def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode("utf-8")

def integer(n):
    return {"type": "integer", "value": str(n)}

def rational(n, d):
    return {"type": "rational", "numerator": str(n), "denominator": str(d)}

def request():
    return {"schema_version": "0.1", "request_id": "fixture-success-01",
            "capability_id": "math.rational.add", "capability_revision": "1",
            "arguments": {"a": integer(2), "b": rational(1, 3)},
            "precision": {"mode": "exact"}, "assumptions": ["synthetic exact operands"],
            "limits": {"wall_time_ms": 10000, "memory_bytes": 268435456}}

def ref(name):
    return {"source_id": name, "edition": "synthetic fixture",
            "sha256": hashlib.sha256(name.encode("utf-8")).hexdigest()}

def check(dimension):
    return {"schema_version": "0.1", "check_id": "fixture." + dimension,
            "revision": "1", "dimension": dimension, "status": "NOT_RUN",
            "applicability": "UNKNOWN", "target": "output_scalar",
            "regime": "synthetic exact arithmetic", "assumptions": ["fixture only"],
            "reference": None, "method": None, "backend": None, "precision": None,
            "comparison": None, "evidence": [], "reason": "Not a real scientific check",
            "limitations": ["Synthetic fixture, no actual execution."]}

def result(req):
    obj = request()
    plan = plan_resources(req)
    checks = {key: check(key) for key in ("mathematical", "numerical", "physical", "empirical")}
    checks["mathematical"].update(status="PASS", applicability="APPLICABLE",
        reference=ref("expected-fixture"), method="exact comparison", backend="fixture",
        precision="exact", evidence=[ref("observed-fixture")],
        comparison={"criterion": "ABSOLUTE_DIFFERENCE_LE_TOLERANCE",
                    "expected": rational(7, 3), "observed": rational(7, 3),
                    "absolute_tolerance": integer(0), "uncertainty": integer(0),
                    "unit": "dimensionless", "tolerance_rationale": "Exact fixture equality"})
    return {"schema_version": "0.1", "record_scope": "SYNTHETIC_FIXTURE",
            "request_id": obj["request_id"], "capability_id": obj["capability_id"],
            "capability_revision": "1", "request_sha256": request_digest(req),
            "execution_status": "SUCCESS", "error": None, "output": rational(7, 3),
            "units": "dimensionless", "precision": obj["precision"],
            "assumptions": obj["assumptions"],
            "domain_assumptions": ["Operands are dimensionless exact scalars."],
            "backend": {"profile_id": "asc-python-symbolic", "runtime": "synthetic runtime",
                        "method": "synthetic result", "source_revision": "0"*40,
                        "dependencies": [], "provenance_status": "DECLARED_NOT_AUTHENTICATED"},
            "resources": {"policy_id": plan["policy_id"], "policy_revision": plan["policy_revision"],
                          "effective_limits": plan["effective_limits"],
                          "reported_usage": {"wall_time_ms": 1, "peak_memory_bytes": 1024},
                          "measurement_status": "SYNTHETIC_DECLARATION"},
            "checks": checks, "execution_evidence": [ref("synthetic-run")],
            "limitations": ["No solver executed; synthetic success record."]}

class ResourceTests(unittest.TestCase):
    def test_intersection_is_not_authorization(self):
        plan = plan_resources(encode(request()))
        self.assertEqual(plan["effective_limits"], {"wall_time_ms": 5000, "memory_bytes": 134217728, "result_bytes": 65536})
        self.assertFalse(plan["execution_permitted"])
        self.assertEqual(plan["enforcement_status"], "NOT_IMPLEMENTED")
        self.assertEqual(len(plan["missing_controls"]), 7)

    def test_smaller_request_preserved(self):
        obj = request()
        obj["limits"] = {"wall_time_ms": 100, "memory_bytes": 1000}
        self.assertEqual(plan_resources(encode(obj))["effective_limits"]["wall_time_ms"], 100)
        self.assertEqual(plan_resources(encode(obj))["effective_limits"]["memory_bytes"], 1000)

    def test_no_enable_or_claim_enforcement(self):
        for key, value in (("execution_enabled", True), ("enforcement_status", "VERIFIED"),
                           ("required_controls", []), ("status", "ACTIVE")):
            policy = read_policy()
            policy[key] = value
            with self.subTest(key=key), self.assertRaises(ContractError):
                validate_policy(policy)

    def test_invalid_resource_ceiling(self):
        for value in (True, 0, -1, 30001):
            policy = read_policy()
            policy["ceilings"]["wall_time_ms"] = value
            with self.subTest(value=value), self.assertRaises(ContractError):
                validate_policy(policy)

    def test_wire_policy_rejected(self):
        obj = request()
        obj["policy"] = read_policy()
        with self.assertRaises(ContractError):
            plan_resources(encode(obj))

class SuccessFixtureTests(unittest.TestCase):
    def setUp(self):
        self.req = encode(request())
        self.record = result(self.req)

    def reject(self, mutate):
        obj = copy.deepcopy(self.record)
        mutate(obj)
        with self.assertRaises(ContractError):
            decode_success_fixture(self.req, encode(obj))

    def test_valid_synthetic_record(self):
        self.assertEqual(decode_success_fixture(self.req, encode(self.record)), self.record)

    def test_success_does_not_require_scientific_pass(self):
        self.record["checks"]["mathematical"] = check("mathematical")
        self.assertEqual(decode_success_fixture(self.req, encode(self.record))["checks"]["mathematical"]["status"], "NOT_RUN")

    def test_scientific_failure_can_coexist_with_execution_success(self):
        self.record["checks"]["mathematical"]["status"] = "FAIL"
        self.record["checks"]["mathematical"]["comparison"]["expected"] = integer(2)
        self.assertEqual(decode_success_fixture(self.req, encode(self.record))["checks"]["mathematical"]["status"], "FAIL")

    def test_wrong_request_and_digest(self):
        self.reject(lambda r: r.update(request_id="different"))
        self.reject(lambda r: r.update(request_sha256="0"*64))
        with self.assertRaises(ContractError):
            decode_success_fixture(self.req+b" ", encode(self.record))

    def test_no_production_success_or_error(self):
        self.reject(lambda r: r.update(record_scope="PRODUCTION"))
        self.reject(lambda r: r.update(error={"code": "FAILED"}))
        self.reject(lambda r: r.update(execution_status="DENIED"))

    def test_output_units_assumptions_and_type(self):
        self.reject(lambda r: r.update(output=integer(2)))
        self.reject(lambda r: r.update(output=rational(2, 4)))
        self.reject(lambda r: r.update(units="m"))
        self.reject(lambda r: r.update(assumptions=["different"]))
        self.reject(lambda r: r.update(domain_assumptions=[]))

    def test_conclusive_check_must_match_output(self):
        self.reject(lambda r: r["checks"]["mathematical"]["comparison"].update(observed=integer(2), expected=integer(2)))
        self.reject(lambda r: r["checks"]["mathematical"].update(target="unrelated"))
        self.reject(lambda r: r["checks"]["mathematical"]["comparison"].update(unit="s"))

    def test_no_empirical_certification(self):
        c = copy.deepcopy(self.record["checks"]["mathematical"])
        c.update(dimension="empirical", check_id="fixture.empirical")
        self.reject(lambda r: r["checks"].update(empirical=c))

    def test_backend_and_provenance(self):
        self.reject(lambda r: r["backend"].update(profile_id="wrong"))
        self.reject(lambda r: r["backend"].update(source_revision="main"))
        self.reject(lambda r: r["backend"].update(provenance_status="VERIFIED"))
        self.reject(lambda r: r["backend"].update(dependencies=[{"name":"a","version":"1","sha256":"bad"}]))

    def test_resource_limits_and_measurement(self):
        self.reject(lambda r: r["resources"]["reported_usage"].update(wall_time_ms=5001))
        self.reject(lambda r: r["resources"]["reported_usage"].update(peak_memory_bytes=True))
        self.reject(lambda r: r["resources"]["effective_limits"].update(memory_bytes=268435456))
        self.reject(lambda r: r["resources"].update(measurement_status="MEASURED"))
        self.reject(lambda r: r["resources"].update(policy_revision="2"))

    def test_result_byte_limit_and_duplicate_fields(self):
        policy = read_policy()
        policy["ceilings"]["result_bytes"] = 1024
        with self.assertRaises(ContractError):
            decode_success_fixture(self.req, encode(self.record), policy=policy)
        data = encode(self.record).replace(b'"record_scope":"SYNTHETIC_FIXTURE"', b'"record_scope":"SYNTHETIC_FIXTURE","record_scope":"SYNTHETIC_FIXTURE"')
        with self.assertRaises(ContractError):
            decode_success_fixture(self.req, data)

    def test_invalid_evidence_and_duplicate_checks(self):
        self.reject(lambda r: r.update(execution_evidence=[]))
        self.reject(lambda r: r["execution_evidence"][0].update(sha256="latest"))
        self.reject(lambda r: r["checks"]["numerical"].update(check_id="fixture.mathematical"))

    def test_unknown_extra_fields_and_bad_json(self):
        self.reject(lambda r: r.update(approval=True))
        for payload in (b"{", b"\xff", b"[]", b" " * 65537):
            with self.subTest(payload=payload[:10]), self.assertRaises(ContractError):
                decode_success_fixture(self.req, payload)

    def test_proposal_domain_guard(self):
        obj = request()
        obj["capability_id"] = "math.rational.divide"
        obj["arguments"]["b"] = integer(0)
        req = encode(obj)
        record = copy.deepcopy(self.record)
        record.update(capability_id=obj["capability_id"], request_sha256=request_digest(req))
        with self.assertRaises(ContractError):
            decode_success_fixture(req, encode(record))
