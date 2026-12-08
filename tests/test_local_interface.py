"""Exercise the provider-neutral developer API, malformed wire data and offline verification."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from asc.contracts import ContractError, preview_request
from asc.local import discover, execute, make_request, make_reviewed_request, verify_result
from asc.local_kernel import validate_local_acceptance

ROOT = Path(__file__).resolve().parents[1]
ONE = {"type": "integer", "value": "1"}
P = {"type": "polynomial", "coefficients": [ONE, ONE]}
ARGS = {"a": P, "b": ONE}


class LocalInterfaceTests(unittest.TestCase):
    def test_discovery_policies(self):
        catalog = discover()
        self.assertEqual(len({s["id"] for s in catalog["capabilities"]}), 20)
        integral = next(op for op in catalog["capabilities"] if op["id"] == "math.polynomial.integrate")
        self.assertEqual((integral["normalization"], integral["max_output_degree"]), ("F(0)=0", 32))
        self.assertEqual(integral["arguments"], {"a": "polynomial"})
        general = next(op for op in catalog["capabilities"] if op["id"] == "math.matrix.solve_general")
        self.assertEqual(general["supported_revisions"], ["1", "2"])
        definite = next(op for op in catalog["capabilities"] if op["id"] == "math.polynomial.integrate_definite")
        self.assertEqual(definite["arguments"], {"a": "polynomial", "lower": "scalar", "upper": "scalar"})
        self.assertEqual(general["output"], "linear_solution")
        self.assertEqual(general["argument_shapes"], {"a": "m by n", "b": "m by 1"})
        self.assertFalse(catalog["production_enabled"])
        for key, policy in catalog["policies"].items():
            payload = make_request("math.polynomial.evaluate", ARGS, policy=key)
            self.assertEqual(json.loads(payload)["limits"], policy)
            with self.assertRaises(ContractError):
                preview_request(payload)

    def test_revision_and_definite_integral_keys_are_closed(self):
        with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError):
            for op, arguments, revision in (
                    ("math.polynomial.evaluate", ARGS, "2"),
                    ("math.matrix.solve_general", {}, "3"),
                    ("math.polynomial.integrate_definite", {"a": P, "b": ONE}, "1"),
                    ("math.polynomial.integrate_definite", {"a": P, "lower": P, "upper": ONE}, "1")):
                with self.subTest(op=op, revision=revision), self.assertRaises(ContractError):
                    make_request(op, arguments, capability_revision=revision)

    @unittest.skipUnless(discover()["host_availability"] == "REQUIRES_PER_RUN_CONTROLS", "requires supported host")
    def test_cli_runs_and_replays_both_new_contracts(self):
        from tempfile import TemporaryDirectory
        zero = {"type": "integer", "value": "0"}
        a = {"type": "matrix", "rows": 1, "columns": 1, "values": [[zero]]}
        b = dict(a, values=[[ONE]])
        polynomial = {"type": "polynomial", "coefficients": [zero] * 32 + [ONE]}
        cases = (("math.matrix.solve_general", {"a": a, "b": b}, "2"),
                 ("math.polynomial.integrate_definite", {"a": polynomial, "lower": zero, "upper": ONE}, "1"))
        with TemporaryDirectory() as tmp:
            path, receipt_path = Path(tmp) / "request.json", Path(tmp) / "receipt.json"
            for op, arguments, revision in cases:
                with self.subTest(op=op):
                    payload = make_request(op, arguments, capability_revision=revision)
                    path.write_bytes(payload)
                    run = subprocess.run([sys.executable, "-m", "asc.local", "run", str(path)],
                                         cwd=ROOT, capture_output=True, timeout=15, check=True)
                    receipt_path.write_bytes(run.stdout)
                    receipt = json.loads(run.stdout)
                    self.assertEqual(receipt["capability_revision"], revision)
                    value = receipt["output"]
                    if revision == "2":
                        self.assertEqual(value["classification"], "INCONSISTENT")
                        self.assertEqual(value["inconsistency_witness"]["values"][0][0]["numerator"], "1")
                    else:
                        self.assertEqual(value, {"type": "rational", "numerator": "1", "denominator": "33"})
                    replay = subprocess.run([sys.executable, "-m", "asc.local", "verify", str(path), str(receipt_path)],
                                            cwd=ROOT, capture_output=True, timeout=15, check=True)
                    self.assertEqual(json.loads(replay.stdout)["mathematical"], "PASS")

    def test_invalid_input_denied_before_launch(self):
        with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError):
            for name, args in (("math.polynomial.evaluate", {"a": P}), ("math.polynomial.unknown", ARGS),
                               ("math.polynomial.integrate", ARGS),
                               ("math.matrix.transpose", {"a": P}), ("math.rational.divide", ARGS)):
                with self.subTest(name=name), self.assertRaises(ContractError):
                    make_request(name, args)
            for bad in (b"{}", b"[", b"x" * 16385, b'{"schema_version":1,"schema_version":1}'):
                with self.assertRaises(ContractError):
                    execute(bad)

    def test_reviewed_profile_denies_other_values_before_launch(self):
        payload = json.loads(make_reviewed_request("gcd"))
        payload["arguments"]["a"]["value"] = "123"
        with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError), self.assertRaises(ContractError):
            execute(json.dumps(payload).encode("ascii"), profile="reviewed-scalar")

    def test_registry_rejects_scope_expansion(self):
        registry = json.loads((ROOT / "state/local_capabilities.json").read_text(encoding="utf-8"))
        validate_local_acceptance(registry)
        for update in ({"production_enabled": True}, {"supervised_platforms": ["windows_x64"]},
                       {"additional_capability_revisions": {"math.rational.add": ["2"]}},
                       {"capability_revisions": {"math.matrix.unknown": "1"}}):
            with self.subTest(update=update), self.assertRaises(ContractError):
                validate_local_acceptance({**registry, **update})

    def test_general_solve_requires_a_single_matching_rhs_before_launch(self):
        a = {"type": "matrix", "rows": 1, "columns": 2, "values": [[ONE, ONE]]}
        with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError):
            for bad in (a, {"type": "matrix", "rows": 2, "columns": 1, "values": [[ONE], [ONE]]}):
                with self.subTest(b=bad), self.assertRaises(ContractError):
                    make_request("math.matrix.solve_general", {"a": a, "b": bad})

    def test_archived_results_replay_without_a_worker(self):
        state = json.loads((ROOT / "state/workspace_construction.json").read_text(encoding="utf-8"))
        integral = state["exact_kernel_expansion"]["normalized_antiderivative"]["verified_example"]
        systems = state["exact_kernel_expansion"]["general_linear_systems"]["verified_example"]
        for pin in (state["local_interface"]["verified_example"], integral, systems):
            with self.subTest(path=pin["path"]):
                raw = (ROOT / pin["path"]).read_text(encoding="utf-8")
                self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(), pin["sha256_lf"])
                sample = json.loads(raw)
                self.assertEqual(sample["checked_out_revision"], pin["head"])
                payload = sample["request_utf8"].encode()
                with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError):
                    audit = verify_result(payload, sample["receipt"])
                    if pin == integral:
                        altered = copy.deepcopy(sample["receipt"])
                        altered["output"]["coefficients"][0] = sample["changed_constant"]
                        failed = verify_result(payload, altered)
                        self.assertEqual(failed, sample["changed_constant_offline_check"])
                        self.assertEqual((failed["byte_binding"], failed["mathematical"]), ("MATCH", "FAIL"))
                    if pin == systems:
                        altered = copy.deepcopy(sample["receipt"])
                        altered["output"]["nullspace_basis"] = []
                        self.assertEqual(verify_result(payload, altered), sample["omitted_basis_check"])
                        self.assertEqual(sample["omitted_basis_check"]["mathematical"], "FAIL")
                self.assertEqual(audit, sample["offline_mathematical_check"])
                self.assertEqual(audit["mathematical"], "PASS")
                self.assertEqual(sample["receipt"]["output"], sample["independent_expected"])

    def test_cli_json_failure(self):
        r = subprocess.run([sys.executable,"-m","asc.local","run"], cwd=ROOT, input=b"{}", capture_output=True,
                           timeout=10)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["code"], "INVALID_INPUT")

    def test_unsupported_platform_refuses_launch(self):
        with patch("sys.platform", "unknown"):
            receipt = execute(make_request("math.polynomial.evaluate", ARGS))
        self.assertEqual(receipt["code"], "UNSUPPORTED_PLATFORM")
        self.assertIsNone(receipt["usage"]["worker_pid"])

    @unittest.skipUnless(discover()["host_availability"] == "REQUIRES_PER_RUN_CONTROLS", "requires supported host")
    def test_verification_and_cancellation(self):
        payload = make_request("math.polynomial.evaluate", ARGS)
        row = execute(payload)
        self.assertEqual(row["checks"]["mathematical"], "PASS", row)
        self.assertEqual(verify_result(payload, row)["mathematical"], "PASS")
        self.assertEqual(verify_result(payload + b" ", row)["mathematical"], "FAIL")
        altered = copy.deepcopy(row)
        altered["output"]["numerator"] = "3"
        self.assertEqual(verify_result(payload, altered)["mathematical"], "FAIL")
        stop = threading.Event()
        stop.set()
        self.assertEqual(execute(payload, cancel=stop)["status"], "CANCELLED")

    @unittest.skipUnless(discover()["host_availability"] == "REQUIRES_PER_RUN_CONTROLS", "requires supported host")
    def test_antiderivative_output_limit_is_bound_in_worker(self):
        p = {"type": "polynomial", "coefficients": [{"type": "integer", "value": "0"}] * 32 + [ONE]}
        payload = make_request("math.polynomial.integrate", {"a": p})
        row = execute(payload)
        self.assertEqual((row["status"], row["code"], row["output"]), ("ERROR", "OUTPUT_LIMIT_EXCEEDED", None))
        self.assertEqual(row["worker_request_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(verify_result(payload, row)["mathematical"], "NOT_RUN")

    @unittest.skipUnless(discover()["host_availability"] == "REQUIRES_PER_RUN_CONTROLS", "requires supported host")
    def test_singular_error_is_bound_and_has_no_result(self):
        zero = {"type": "integer", "value": "0"}
        m = {"type": "matrix", "rows": 1, "columns": 1, "values": [[zero]]}
        payload = make_request("math.matrix.inverse", {"a": m})
        row = execute(payload)
        self.assertEqual((row["status"], row["code"], row["output"]), ("ERROR", "INVALID_OPERATION", None))
        self.assertEqual(row["worker_request_sha256"], row["request_sha256"])
        self.assertEqual(verify_result(payload, row)["mathematical"], "NOT_RUN")
