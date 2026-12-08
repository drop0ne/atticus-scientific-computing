"""Ordinary users can discover the candidate; no held request launches work."""
import hashlib
import unittest
from unittest.mock import patch

from asc.contracts import ContractError
from asc.local import discover, execute, make_reviewed_request, verify_result


class DefaultProfileInterface(unittest.TestCase):
    profile = "windows-default-deny"

    def test_held_profile_has_no_execution_fallback(self):
        descriptor = discover()["profiles"][self.profile]
        self.assertEqual(descriptor["acceptance"], "HOLD")
        self.assertFalse(descriptor["ordinary_execution"])
        with patch("asc.local._run", side_effect=AssertionError), patch("asc.local.run_trusted", side_effect=AssertionError):
            for case in ("add", "multiply", "divide", "gcd", "wide", "division_zero", "overflow"):
                request = make_reviewed_request(case) + b"\n"
                result = execute(request, profile=self.profile)
                self.assertEqual((result["status"], result["code"], result["output"]),
                                 ("UNAVAILABLE", "PROFILE_NOT_ADMITTED", None))
                self.assertEqual(result["request_sha256"], hashlib.sha256(request).hexdigest())
                self.assertIsNone(result["worker_request_sha256"])
                self.assertEqual(verify_result(request, result, profile=self.profile)["mathematical"], "NOT_RUN")
            with self.assertRaises(ContractError):
                execute(b"{}", profile=self.profile)

    def test_verified_profile_receipt_cannot_be_relabeled(self):
        request = make_reviewed_request("add")
        result = execute(request, profile=self.profile)
        result.update(scope="WINDOWS_STRUCTURED_TRANSPORT_TRIAL", schema_version=1, mode="arithmetic",
                      status="SUCCESS", worker_request_sha256=result["request_sha256"],
                      output={"type": "rational", "numerator": "1", "denominator": "6"})
        self.assertEqual(verify_result(request, result, profile=self.profile)["mathematical"], "FAIL")
