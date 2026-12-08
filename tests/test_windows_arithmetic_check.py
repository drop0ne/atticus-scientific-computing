"""Check the fixed Windows arithmetic oracle without starting a worker."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

from asc.contracts import MAX_REQUEST_BYTES
from asc.dev_windows_arithmetic_check import verify_fixed_result

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from run_arithmetic_examples import EXAMPLES, example_payload


class WindowsArithmeticOracleTests(unittest.TestCase):
    def test_independent_native_constants_match_canonical_examples(self):
        frames = {
            "add": 0x45410601, "multiply": 0x453E0301,
            "divide": 0x45360301, "gcd": 0x456A0102,
        }
        for capability, a, b, expected in EXAMPLES:
            case = capability.rsplit(".", 1)[1]
            with self.subTest(case=case):
                payload = example_payload(capability, a, b)
                row = verify_fixed_result(case, payload, frames[case])
                self.assertEqual((row["status"], row["code"]), ("PASS", None))
                self.assertEqual(row["observed"], expected)
                self.assertEqual(row["expected"], expected)
                self.assertEqual(row["fixture_sha256"], hashlib.sha256(payload).hexdigest())
                self.assertEqual(row["request_sha256"], row["fixture_sha256"])
                self.assertIsNone(row["worker_request_sha256"])

    def test_changed_case_operand_and_equivalent_serialization_fail_linkage(self):
        payload = example_payload(*EXAMPLES[0][:3])
        obj = json.loads(payload)
        obj["arguments"]["a"]["denominator"] = "4"
        for kind, data in (
            ("add", json.dumps(obj).encode("ascii")), ("add", payload + b"\n"), ("multiply", payload),
        ):
            with self.subTest(kind=kind, data=data):
                row = verify_fixed_result(kind, data, 0x45410601)
                self.assertEqual((row["status"], row["code"]), ("FAIL", "FIXTURE_REQUEST_MISMATCH"))
                self.assertNotEqual(row["request_sha256"], row["fixture_sha256"])
                self.assertIsNone(row["observed"])

    def test_invalid_native_termination_is_distinct_from_wrong_math(self):
        payload = example_payload(*EXAMPLES[0][:3])
        for frame in (
            0, -1, True, None, 0xC0000005, 0x145410601, 0x45C10601, 0x45410001,
            0x45410103, 0x45410602, 0x45420C01,  # unknown type, bad integer, unreduced 2/12
        ):
            with self.subTest(frame=frame):
                row = verify_fixed_result("add", payload, frame)
                self.assertEqual((row["status"], row["code"]), ("FAIL", "INVALID_RESULT_FRAME"))
                self.assertIsNone(row["observed"])
        row = verify_fixed_result("add", payload, 0x45410501)  # canonical but wrong 1/5
        self.assertEqual((row["status"], row["code"]), ("FAIL", "MATHEMATICAL_MISMATCH"))
        self.assertEqual(row["observed"], {"type": "rational", "numerator": "1", "denominator": "5"})

    def test_gcd_rejects_rational_alias_and_invalid_inputs(self):
        payload = example_payload(*EXAMPLES[3][:3])
        row = verify_fixed_result("gcd", payload, 0x456A0101)  # 42/1 has the wrong result type
        self.assertEqual(row["code"], "MATHEMATICAL_MISMATCH")
        for kind in ("unknown", [], None):
            self.assertEqual(verify_fixed_result(kind, payload, 0)["code"], "UNKNOWN_FIXTURE")
        for data in (None, b"", bytearray(payload), b"x" * (MAX_REQUEST_BYTES + 1)):
            self.assertEqual(verify_fixed_result("gcd", data, 0)["code"], "INVALID_REQUEST_BYTES")
