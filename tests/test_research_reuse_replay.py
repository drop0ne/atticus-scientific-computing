"""Offline falsification of workflow arithmetic, SDK bindings and recorded measurement claims."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.local import make_request, verify_result
from asc.local_kernel import SIGNATURES, compute, decode_local
from tools import research_reuse_cases as cases
from tools import verify_research_reuse as replay


def _digest(row):
    return hashlib.sha256(json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("ascii")).hexdigest()


def fixture_report():
    """Use deterministic synthetic usage; actual native receipts are a separate measurement."""
    sources = replay._source_hashes(replay.WORKER_SOURCES)
    identity = {"python_version": "3.14.10", "python_build": "3.14.10 synthetic", "python_sha256": "a" * 64,
                "kernel_release": "synthetic", "launcher_sha256": "b" * 64, "dependencies": ["Python standard library"],
                "stdlib": {"fractions": "a" * 64, "math": "BUILT_IN"}, "libpython": {}, "sources": sources}
    samples = []
    for name in cases.WORKFLOWS:
        steps = []
        def call(cap, args, revision="1"):
            request_id = f'reuse-{name.replace("_", "-")}-{len(steps) + 1}'
            wire = make_request(cap, args, capability_revision=revision, request_id=request_id)
            sha = hashlib.sha256(wire).hexdigest()
            code, out = None, None
            try:
                out = compute(decode_local(wire))
            except OutputLimitError:
                code = "OUTPUT_LIMIT_EXCEEDED"
            except ContractError:
                code = "INVALID_OPERATION"
            checks = dict.fromkeys(replay.DIMENSIONS, "NOT_RUN" if code else "NOT_APPLICABLE")
            if not code:
                checks["mathematical"] = "PASS"
            receipt = {"schema_version": "ASC-DEV-WORKER-1", "scope": "TRUSTED_DEVELOPMENT", "kind": "LOCAL_MATH",
                       "probe": None, "request_id": request_id, "request_sha256": sha, "worker_request_sha256": sha,
                       "capability_id": cap, "capability_revision": revision, "interface_profile": "supervised",
                       "limits": {"wall_time_ms": 5000, "memory_bytes": 134217728, "result_bytes": 65536},
                       "usage": {"worker_pid": 7, "exit_code": 0, "wall_ns": 15, "peak_rss_bytes": 5000,
                                 "stdout_bytes": 4000, "stderr_bytes": 0, "user_cpu_s": 0.0, "system_cpu_s": 0.0},
                       "identity": identity.copy(), "controls": {"parent_death_signal": "SIGKILL", "no_new_privs": True,
                            "memory_bytes": 134217728, "seccomp": "x86_64-allowlist-v1", "process_creation": "DENIED",
                            "filesystem": "DENIED", "network": "DENIED", "environment_keys": []},
                       "output": out, "code": code, "status": "ERROR" if code else "SUCCESS", "observations": {},
                       "checks": checks}
            steps.append({"capability": cap, "request": wire.decode("ascii"), "request_sha256": sha,
                          "receipt": receipt, "receipt_sha256": _digest(receipt), "audit": verify_result(wire, receipt),
                          "timing_ns": {"build": 10, "execute": 20, "verify": 7}})
            return out
        result = cases.run_workflow(name, call)
        samples.append({"workflow": name, "repeat": 1, "steps": steps, "output": result,
                        "reference_output": cases.reference(name), "expected": cases.expected(name),
                        "workflow_verified": True, "baseline_verified": True,
                        "timing_ns": {"workflow": 40 * len(steps), "reference": 3, "independent_verify": 4}})
    return {"schema": "ASC-RESEARCH-REUSE-2", "revision": "a" * 40,
            "source_sha256": replay._source_hashes(replay.REPORT_SOURCES), "platform": {"system": "Linux",
            "machine": "x86_64", "kernel": "synthetic"}, "runtime": {"implementation": "CPython", "version": "3.14.10",
            "free_threaded": False}, "catalog": {cap: ["1", "2"] if cap == "math.matrix.solve_general" else ["1"] for cap in SIGNATURES}, "profile": "supervised", "holds": replay.HOLDS.copy(),
            "setup_ns": {"sdk_import": 10, "catalog_discovery": 10}, "repeats": 1, "samples": samples,
            "status": "PASS", "scientific_checks": {"mathematical": "PASS", "physical": "NOT_APPLICABLE",
            "numerical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE", "execution_authenticity": "UNKNOWN"}}


class ReuseReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fixture_report()

    def test_replays_all_workflows_and_fixed_negative_codes_without_execution(self):
        with patch("asc.dev_worker.subprocess.Popen", side_effect=AssertionError("offline verifier launched a worker")):
            verdict = replay.verify_report(self.report, expected_revision="a" * 40)
        self.assertEqual(verdict, {"status": "VERIFIED", "errors": [], "execution_authenticity": "UNKNOWN"})
        self.assertEqual(replay.verify_report(self.report, expected_revision="b" * 40)["status"], "INVALID")

    def test_recomputed_digests_cannot_replace_independent_arithmetic_or_measured_controls(self):
        for field, value in ((("output",), {"type": "integer", "value": "99"}),
                             (("worker_request_sha256",), None), (("controls", "no_new_privs"), 1),
                             (("usage", "wall_ns"), 21), (("usage", "stdout_bytes"), -1),
                             (("usage", "system_cpu_s"), -0.01), (("identity", "kernel_release"), "another-kernel"),
                             (("capability_id",), "math.integer.gcd")):
            with self.subTest(field=field):
                report = deepcopy(self.report)
                step = report["samples"][0]["steps"][0]
                row = step["receipt"]
                target = row if len(field) == 1 else row[field[0]]
                target[field[-1]] = value
                step["receipt_sha256"] = _digest(row)
                step["audit"] = verify_result(step["request"].encode("ascii"), row)
                self.assertEqual(replay.verify_report(report)["status"], "INVALID")

    def test_workflow_dependency_negative_disposition_and_coverage(self):
        report = deepcopy(self.report)
        samples = {s["workflow"]: s for s in report["samples"]}
        # A receipt can be mathematically correct for its own input and still belong to the wrong call.
        samples["scalar_chain"]["steps"][1] = deepcopy(samples["scalar_chain"]["steps"][0])
        self.assertEqual(replay.verify_report(report)["status"], "INVALID")
        for name, new_code in (("polynomial_degree_limit", "INVALID_OPERATION"), ("scalar_zero_divisor", "OUTPUT_LIMIT_EXCEEDED")):
            report = deepcopy(self.report)
            step = next(s for s in report["samples"] if s["workflow"] == name)["steps"][-1]
            step["receipt"]["code"] = new_code
            step["receipt_sha256"] = _digest(step["receipt"])
            self.assertEqual(replay.verify_report(report)["status"], "INVALID")
        report = deepcopy(self.report)
        report["samples"][-1] = deepcopy(report["samples"][0])
        self.assertEqual(replay.verify_report(report)["status"], "INVALID")
        report = deepcopy(self.report)
        report["samples"][0]["steps"].pop()
        self.assertEqual(replay.verify_report(report)["status"], "INVALID")

    def test_cannot_downgrade_witness_request_or_forge_definite_integral(self):
        for name in ("inconsistent_system_v2", "definite_degree_32"):
            with self.subTest(workflow=name):
                report = deepcopy(self.report)
                sample = next(s for s in report["samples"] if s["workflow"] == name)
                step, = sample["steps"]
                args = json.loads(step["request"])["arguments"]
                old = step["receipt"]
                if name == "inconsistent_system_v2":
                    wire = make_request(step["capability"], args, capability_revision="1", request_id=old["request_id"])
                    step["request"], step["request_sha256"] = wire.decode("ascii"), hashlib.sha256(wire).hexdigest()
                    old.update(capability_revision="1", request_sha256=step["request_sha256"],
                               worker_request_sha256=step["request_sha256"], output=cases.expected("inconsistent_system"))
                else:
                    wire = step["request"].encode("ascii")
                    old["output"] = cases._rational("1/32")
                step["receipt_sha256"], step["audit"] = _digest(old), verify_result(wire, old)
                sample["output"] = old["output"]
                self.assertEqual(replay.verify_report(report)["status"], "INVALID")

    def test_archived_schema_requires_its_source_bound_verifier(self):
        report = dict(self.report, schema="ASC-RESEARCH-REUSE-1")
        result = replay.verify_report(report)
        self.assertEqual(result["status"], "INVALID")
        self.assertIn("archived R31 verifier", result["errors"][0])

    def test_duplicate_measurements_cannot_be_relabelled_as_independent_repeats(self):
        report = deepcopy(self.report)
        report["repeats"] = 2
        second = deepcopy(report["samples"])
        for sample in second:
            sample["repeat"] = 2
        report["samples"].extend(second)
        invalid = replay.verify_report(report)
        self.assertEqual(invalid["status"], "INVALID")
        self.assertTrue(any("second execution" in e for e in invalid["errors"]))
        # A repeat may legitimately reuse request bytes and PIDs while supplying
        # a different measured receipt for every step.
        for sample in second:
            for step in sample["steps"]:
                step["receipt"]["usage"]["wall_ns"] += 1
                step["receipt_sha256"] = _digest(step["receipt"])
        self.assertEqual(replay.verify_report(report)["status"], "VERIFIED")

    def test_scope_source_metrics_and_baseline_falsifications(self):
        for path, value in ((("scientific_checks", "execution_authenticity"), "PASS"),
                            (("holds", "production_enabled"), 0), (("repeats",), True), (("catalog",), []),
                            (("samples", 0, "expected"), None), (("samples", 0, "reference_output"), None),
                            (("samples", 0, "baseline_verified"), 1), (("samples", 0, "timing_ns", "workflow"), 1),
                            (("samples", 0, "steps", 0, "timing_ns", "verify"), False),
                            (("samples", 0, "steps", 0, "receipt_sha256"), "e" * 64),
                            (("source_sha256", "asc/local.py"), "b" * 64)):
            with self.subTest(path=path):
                report = deepcopy(self.report)
                target = report
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                self.assertEqual(replay.verify_report(report)["status"], "INVALID")

    def test_cli_preserves_significance_of_bytes_and_rejects_duplicate_json(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "reuse.json"
            path.write_text(json.dumps(self.report), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 0)
            for data in (b'{"schema":"x","schema":"y"}', b'{"metric":NaN}', b'{"incomplete":'):
                path.write_bytes(data)
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(replay.main([str(path)]), 1)
