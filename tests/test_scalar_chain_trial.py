"""Protocol, negative arithmetic and native worker gates for the finite scalar chain."""
from copy import deepcopy
import hashlib
import os
import platform
import sys
import threading
import unittest
from unittest.mock import patch

from asc import dev_scalar_chain as chain, dev_worker
from asc.contracts import ContractError, MAX_REQUEST_BYTES
from tools.run_scalar_chain_comparison import operands, run
from tools.verify_scalar_chain_comparison import verify


NATIVE = sys.platform == "linux" and platform.machine() == "x86_64" and sys.version_info[:3] == (3, 14, 10)


class ScalarPlanTests(unittest.TestCase):
    def test_finite_inputs_and_explicit_domain(self):
        raw = operands("scalar_chain")
        for args in (dict(raw, expression="gcd(a,b)"), dict(raw, left=raw["multiplier"]),
                     dict(raw, divisor={"type": "integer", "value": "1" * 129})):
            with self.assertRaises(ContractError):
                chain.make_request(args)
        good = chain.make_request(raw)
        for data in (b"{", good + b" " * MAX_REQUEST_BYTES, good.replace(b'"arguments":', b'"steps":[], "arguments":')):
            with self.assertRaises(ContractError):
                chain.execute(data)
        self.assertEqual(chain.decode(good)["capability_id"], chain.CAPABILITY)

    def test_each_bound_intermediate_and_first_rejection(self):
        for case, code, steps in (("scalar_chain", None, 4), ("zero_divisor", "INVALID_OPERATION", 4),
                                  ("intermediate_overflow", "OUTPUT_LIMIT_EXCEEDED", 2)):
            data = chain.make_request(operands(case))
            output, actual, trace = chain.compute_chain(data)
            self.assertEqual(actual, code)
            self.assertEqual(len(trace["steps"]), steps)
            self.assertTrue(chain.verify_chain(data, output, actual, trace))
            changed = deepcopy(trace)
            changed["steps"][-1]["request_sha256"] = "0" * 64
            with self.assertRaises(ContractError):
                chain.verify_chain(data, output, actual, changed)
            with self.assertRaises(ContractError):
                chain.verify_chain(data + b" ", output, actual, trace)
        payload = chain.make_request(operands("scalar_chain"))
        answer, _, trace = chain.compute_chain(payload)
        self.assertEqual(answer, {"type": "rational", "numerator": "7", "denominator": "15"})
        for i in range(4):
            changed = deepcopy(trace)
            changed["steps"][i]["output"] = {"type": "integer", "value": "-3"}
            with self.assertRaises(ContractError):
                chain.verify_chain(payload, answer, None, changed)
        fake = deepcopy(trace["steps"][:2])
        fake[-1].update(code="OUTPUT_LIMIT_EXCEEDED", output=None)
        with self.assertRaises(ContractError):
            chain.verify_chain(payload, None, "OUTPUT_LIMIT_EXCEEDED", {"steps": fake})

    def test_an_unsupported_host_never_returns_an_inprocess_answer(self):
        wire = chain.make_request(operands("scalar_chain"))
        with patch.object(sys, "platform", "unsupported"), patch.object(chain, "compute_chain", side_effect=AssertionError):
            row = chain.execute(wire)
        self.assertEqual((row["status"], row["code"]), ("UNAVAILABLE", "UNSUPPORTED_PLATFORM"))
        self.assertIsNone(row["usage"]["worker_pid"])
        self.assertIsNone(row["worker_request_sha256"])
        self.assertIsNone(row["output"])


@unittest.skipUnless(NATIVE, "requires pinned Linux x86-64")
class NativeComposition(unittest.TestCase):
    def assert_reaped(self, row):
        pid = row["usage"]["worker_pid"]
        self.assertIs(type(pid), int)
        with self.assertRaises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
        with self.assertRaises(ProcessLookupError):
            os.killpg(pid, 0)

    def test_precancel_memory_floor_and_inflight_cancellation(self):
        wire = chain.make_request(operands("scalar_chain"))
        cancel = threading.Event()
        cancel.set()
        early = chain.execute(wire, cancel=cancel)
        self.assertEqual(early["code"], "CANCELLED")
        self.assertIsNone(early["usage"]["worker_pid"])
        limited = chain.execute(chain.make_request(operands("scalar_chain"), memory_bytes=1))
        self.assertEqual(limited["code"], "CONTROL_UNAVAILABLE")
        self.assertIsNone(limited["usage"]["worker_pid"])
        cancel.clear()
        validate = dev_worker._validate_ready
        def cancel_after_verified_hello(*args, **kwargs):
            validate(*args, **kwargs)
            cancel.set()
        with patch.object(dev_worker, "_validate_ready", side_effect=cancel_after_verified_hello):
            stopped = chain.execute(wire, cancel=cancel)
        self.assertTrue(stopped["controls"]["no_new_privs"])
        self.assertEqual(stopped["controls"]["process_creation"], "DENIED")
        self.assertGreater(stopped["worker_phases_ns"]["launch_to_verified_ready"], 0)
        self.assertEqual(stopped["code"], "CANCELLED")
        self.assertIsNone(stopped["worker_request_sha256"])
        self.assertIsNone(stopped["output"])
        self.assert_reaped(stopped)
        recovery = chain.execute(wire)
        self.assertEqual(recovery["checks"]["mathematical"], "PASS")

    def test_exact_max_size_and_native_deadline(self):
        wire = chain.make_request(operands("scalar_chain"))
        wire += b" " * (MAX_REQUEST_BYTES - len(wire))
        r = chain.execute(wire)
        self.assertEqual(r["worker_request_sha256"], hashlib.sha256(wire).hexdigest())
        self.assertEqual((r["status"], r["usage"]["exit_code"]), ("SUCCESS", 0))
        self.assertTrue(chain.verify_chain(wire, r["output"], r["code"], r["observations"]))
        self.assert_reaped(r)
        expiry = chain.execute(chain.make_request(operands("scalar_chain"), wall_time_ms=1))
        self.assertEqual(expiry["code"], "DEADLINE_EXCEEDED")
        self.assertIsNone(expiry["worker_request_sha256"])
        self.assertIsNone(expiry["output"])
        self.assert_reaped(expiry)

    def test_offline_comparison_rejects_misattributed_launches_and_reused_receipts(self):
        report = run(1)
        self.assertEqual(verify(report)["status"], "PASS")
        self.assertEqual(report["comparison"]["sequential_worker_launches"], 4)
        self.assertEqual(report["comparison"]["single_worker_launches"], 1)
        invalid = deepcopy(report)
        invalid["comparison"]["single_worker_launches"] = 4
        self.assertEqual(verify(invalid)["status"], "FAIL")
        invalid = deepcopy(report)
        invalid["controls"][0] = deepcopy(invalid["samples"][0]["single_worker"])
        self.assertEqual(verify(invalid)["status"], "FAIL")
        invalid = deepcopy(report)
        invalid["samples"][0]["sequential"]["steps"][0]["receipt"]["controls"]["network"] = "PERMITTED"
        self.assertEqual(verify(invalid)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
