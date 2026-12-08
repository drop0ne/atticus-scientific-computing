"""Check developer-only scope and evidence identity independently of execution."""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from asc.contracts import ContractError
from asc.developer_acceptance import validate_developer_acceptance


STATE = Path(__file__).resolve().parents[1] / "state"


class DeveloperAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((STATE / "developer_acceptance.json").read_text(encoding="utf-8"))
        self.proposals = json.loads((STATE / "capability_proposals.json").read_text(encoding="utf-8"))

    def test_reviewed_registry_reconciles_four_scopes(self):
        self.assertEqual(validate_developer_acceptance(self.record, self.proposals), 4)

    def test_rejects_implicit_scope_and_version_expansion(self):
        for change in ({"schema_version": True}, {"revision": "2"}, {"allow_remote": True},
                       {"public_execution": True}, {"untrusted_execution": True},
                       {"production_enabled": 0}, {"production_enabled": True}, {"decision": "APPROVED"},
                       {"backend": "sympy"}, {"runtime": "latest"},
                       {"required_worker_controls": []}, {"production_promotion_requires": []}):
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_developer_acceptance(self.record | change, self.proposals)

    def test_rejects_unsupported_platform_capability_or_evidence(self):
        changes = (
            ("platforms", "windows_x64", {"direct": "TRUSTED_ONLY", "worker": "REQUIRES_ALL_CONTROLS"}),
            ("platforms", "linux_x86_64", {"direct": "TRUSTED_ONLY", "worker": "OPTIONAL_CONTROLS"}),
            ("operations", "math.rational.divide", "2"),
            ("operations", "math.rational.solve", "1"),
            ("evidence", "direct_tested_head", "main"),
            ("evidence", "worker_tests", ""),
        )
        for section, key, value in changes:
            with self.subTest(section=section, key=key), self.assertRaises(ContractError):
                data = deepcopy(self.record)
                data[section][key] = value
                validate_developer_acceptance(data, self.proposals)

    def test_rejects_drift_between_developer_record_and_proposals(self):
        for key, value in (("revision", "2"), ("output_type", "integer"), ("domain", "other")):
            with self.subTest(field=key), self.assertRaises(ContractError):
                proposals = deepcopy(self.proposals)
                divide = next(p for p in proposals["proposals"] if p["capability_id"] == "math.rational.divide")
                divide[key] = value
                validate_developer_acceptance(self.record, proposals)
        divide = next(p for p in self.proposals["proposals"] if p["capability_id"] == "math.rational.divide")
        divide["arguments"]["b"]["nonzero"] = False
        with self.assertRaises(ContractError):
            validate_developer_acceptance(self.record, self.proposals)
