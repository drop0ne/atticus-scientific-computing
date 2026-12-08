"""Independent observations of the fixed local worker and its Linux controls."""
import errno
import hashlib
import io
import json
import os
import platform
import sys
import sysconfig
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from asc import dev_worker
from asc.contracts import ContractError, MAX_REQUEST_BYTES
from asc.dev_worker import run_probe, run_trusted
from asc.registry import preview_candidate_request
from asc.results import decode_success_fixture
from tools.worker_cancellation import cancel_wait_probe, diagnostic


ROOT = Path(__file__).resolve().parents[1]
LINUX_X64 = sys.platform == "linux" and platform.machine().lower() == "x86_64" and sys.maxsize > 2**32
PINNED = (
    platform.python_implementation() == "CPython"
    and platform.python_version() == (ROOT / ".python-version").read_text(encoding="ascii").strip()
    and sys.version_info.releaselevel == "final"
    and not sysconfig.get_config_var("Py_GIL_DISABLED")
)


def request(*, wall_ms=3000, memory_bytes=128 * 1024 * 1024):
    return {
        "schema_version": "0.1",
        "request_id": "worker-oracle-01",
        "capability_id": "math.rational.add",
        "capability_revision": "1",
        "arguments": {
            "a": {"type": "rational", "numerator": "1", "denominator": "7"},
            "b": {"type": "rational", "numerator": "-2", "denominator": "5"},
        },
        "precision": {"mode": "exact"},
        "assumptions": ["synthetic dimensionless operands"],
        "limits": {"wall_time_ms": wall_ms, "memory_bytes": memory_bytes},
    }


def encode(value):
    return json.dumps(value, separators=(",", ":")).encode("utf-8")


class ProtocolTests(unittest.TestCase):
    def test_pre_ready_read_reports_only_known_artifacts_with_stable_descriptor(self):
        worker_dir = Path("/proc") / "999"
        cases = ((str(ROOT / "asc/dev_worker_child.py"), "SOURCE_ASC_DEV_WORKER_CHILD_PY"),
                 ("fixed-interpreter", "CPYTHON_EXECUTABLE"), (dev_worker.LAUNCHER, "RESOURCE_LAUNCHER"),
                 (os.path.join("/reviewed-runtime", "libpython3.14.so.1.0"), "CPYTHON_SHARED_LIBRARY"),
                 ("/unrelated/libpython3.14.so.1.0", "UNKNOWN"), ("/private/canary", "UNKNOWN"))
        for target, label in cases:
            with self.subTest(label=label, target=target):
                calls = []
                def readlink(path):
                    calls.append(str(path))
                    return target if path != "/proc/self/exe" else "fixed-interpreter"
                call = b"0 0x11 0x1234 0xbeef 0x0"
                def opened(path, mode):
                    self.assertEqual(mode, "rb")
                    return io.BytesIO(call if path.name == "syscall" else b"")
                cfg = {"LIBDIR": "/reviewed-runtime", "LDLIBRARY": "libpython3.14.so", "INSTSONAME": "libpython3.14.so.1.0"}
                with (patch.object(Path, "open", opened), patch.object(os, "readlink", side_effect=readlink),
                      patch.object(sysconfig, "get_config_var", side_effect=cfg.get)):
                    observed = dev_worker._bootstrap_readback(999)
                self.assertEqual(observed, {"syscall_number": 0, "read_target": label})
                self.assertEqual(calls, [str(worker_dir / "fd" / "17"), "/proc/self/exe"])
        reads = iter((b"0 0x11 0x1234", b"0 0x14 0xbeef"))
        def changed(path, mode):
            return io.BytesIO(next(reads) if path.name == "syscall" else b"")
        with patch.object(Path, "open", changed), patch.object(os, "readlink", return_value="fixed-interpreter"):
            self.assertEqual(dev_worker._bootstrap_readback(999), {"syscall_number": 0, "read_target": "UNKNOWN"})
        with patch.object(os, "readlink", side_effect=PermissionError):
            self.assertEqual(dev_worker._read_target_label(worker_dir, 3), "UNKNOWN")
        for sample in ("running", "-1", "0", "1 0x11", "0 0x0", "0 0xFFFFFFFFFFFFFFFF", "0 malformed"):
            self.assertIsNone(dev_worker._read_fd(sample))

    def test_malformed_bytes_and_request_selected_execution_fields(self):
        for field in ("probe", "command", "environment", "backend_path"):
            with self.subTest(field=field):
                data = request()
                data[field] = "environment"
                with self.assertRaises(ContractError):
                    run_trusted(encode(data))
        for payload in (b"{", b"\xff", b" " * (MAX_REQUEST_BYTES + 1)):
            with self.subTest(length=len(payload)), self.assertRaises(ContractError):
                run_trusted(payload)

    @unittest.skipUnless(LINUX_X64, "Linux is required to reach the runtime gate")
    def test_unpinned_runtime_fails_before_launch(self):
        with patch.object(platform, "python_version", return_value="0.0.0"):
            result = run_trusted(encode(request()))
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(result["code"], "UNSUPPORTED_RUNTIME")
        self.assertIsNone(result["usage"]["worker_pid"])
        self.assertIsNone(result["output"])

    def test_unknown_local_probe_is_rejected(self):
        with self.assertRaises(ContractError):
            run_probe("not-a-workload", encode(request()))

    def test_only_a_fresh_timeout_probe_event_can_receive_start(self):
        data = encode(request())
        event = threading.Event()
        with self.assertRaises(ContractError):
            run_probe("io", data, started=event)
        event.set()
        with self.assertRaises(ContractError):
            run_probe("timeout", data, started=event)

    def test_preview_never_dispatches_a_worker(self):
        data = encode(request())
        result = preview_candidate_request(data)
        self.assertEqual(result["execution_status"], "UNAVAILABLE")
        self.assertIsNone(result["output"])

    def test_unsupported_platform_has_no_result(self):
        # Exercise real Windows on CI. Linux also exercises the fail-closed branch.
        unsupported = sys.platform if not LINUX_X64 else "unsupported"
        with patch.object(sys, "platform", unsupported):
            result = run_trusted(encode(request()))
        self.assertEqual(result["status"], "UNAVAILABLE", result)
        self.assertEqual(result["code"], "UNSUPPORTED_PLATFORM", result)
        self.assertIsNone(result["output"])
        self.assertIsNone(result["usage"]["worker_pid"])
        self.assertFalse(result["controls"])


@unittest.skipUnless(LINUX_X64 and PINNED, "worker enforcement requires pinned Linux x86-64 CPython")
class LinuxWorkerTests(unittest.TestCase):
    def assert_failure(self, row, status, code):
        self.assertEqual(row["status"], status, row)
        self.assertEqual(row["code"], code, row)
        self.assertIsNone(row["output"])
        self.assertEqual(set(row["checks"].values()), {"NOT_RUN"})

    def test_real_arithmetic_exact_bytes_and_measured_usage(self):
        data = encode(request())
        expected = {"type": "rational", "numerator": "-9", "denominator": "35"}
        digests = []
        for payload in (data, data + b"\n"):
            with self.subTest(trailing_newline=payload.endswith(b"\n")):
                start = time.monotonic_ns()
                result = run_trusted(payload)
                end = time.monotonic_ns()
                self.assertEqual(result["status"], "SUCCESS", result)
                self.assertIsNone(result["code"])
                self.assertEqual(result["output"], expected)
                self.assertEqual(result["scope"], "TRUSTED_DEVELOPMENT")
                self.assertEqual(result["kind"], "ARITHMETIC")
                self.assertEqual(result["checks"], {
                    "mathematical": "PASS",
                    "numerical": "NOT_APPLICABLE",
                    "physical": "NOT_APPLICABLE",
                    "empirical": "NOT_APPLICABLE",
                })
                digest = hashlib.sha256(payload).hexdigest()
                self.assertEqual(result["request_sha256"], digest)
                digests.append(digest)
                measured = result["usage"]
                self.assertGreater(measured["wall_ns"], 0)
                self.assertLessEqual(measured["wall_ns"], end - start)
                self.assertGreater(measured["peak_rss_bytes"], 0)
                self.assertGreater(measured["stdout_bytes"], 0)
                self.assertLessEqual(measured["stdout_bytes"] + measured["stderr_bytes"], 65536)
                with self.assertRaises(ContractError):
                    decode_success_fixture(payload, encode(result))
        self.assertEqual(len(set(digests)), 2)

    def test_incomplete_handshake_mismatched_bytes_and_wrong_answer_are_rejected(self):
        exchange = dev_worker._exchange
        cases = (
            ("missing control", lambda ready, reply: ready["controls"].pop("network")),
            ("missing identity", lambda ready, reply: ready.pop("identity")),
            ("changed digest", lambda ready, reply: reply.update(request_sha256="0" * 64)),
            ("wrong answer", lambda ready, reply: reply["output"].update(numerator="9")),
        )
        for name, mutate in cases:
            with self.subTest(name=name):
                def damaged_response(*args):
                    data, failure = exchange(*args)
                    self.assertIsNone(failure)
                    ready, reply = map(json.loads, data.splitlines())
                    mutate(ready, reply)
                    return encode(ready) + b"\n" + encode(reply) + b"\n", None

                with patch.object(dev_worker, "_exchange", side_effect=damaged_response):
                    row = run_trusted(encode(request()))
                self.assertEqual(row["status"], "ERROR", row)
                self.assertIsNone(row["output"])
                if name == "wrong answer":
                    self.assertEqual(row["code"], "VERIFICATION_FAILED")
                    self.assertEqual(row["checks"]["mathematical"], "FAIL")
                else:
                    self.assertEqual(row["code"], "INVALID_WORKER_RECORD")
                    self.assertEqual(row["checks"]["mathematical"], "NOT_RUN")

    def test_remaining_operations_receive_individual_mathematical_checks(self):
        data = request()
        rational_results = (("multiply", "-2", "35"), ("divide", "-5", "14"))
        for operation, numerator, denominator in rational_results:
            with self.subTest(operation=operation):
                data["capability_id"] = "math.rational." + operation
                row = run_trusted(encode(data))
                self.assertEqual(row["status"], "SUCCESS", row)
                self.assertEqual(row["output"], {
                    "type": "rational", "numerator": numerator, "denominator": denominator,
                })
                self.assertEqual(row["checks"]["mathematical"], "PASS")
        data["capability_id"] = "math.integer.gcd"
        data["arguments"] = {"a": {"type": "integer", "value": "-48"},
                             "b": {"type": "integer", "value": "18"}}
        row = run_trusted(encode(data))
        self.assertEqual(row["status"], "SUCCESS", row)
        self.assertEqual(row["output"], {"type": "integer", "value": "6"})
        self.assertEqual(row["checks"]["mathematical"], "PASS")

    def test_evidence_binds_toolchain_source_and_effective_memory_ceiling(self):
        memory = 96 * 1024 * 1024
        result = run_trusted(encode(request(memory_bytes=memory)))
        self.assertEqual(result["status"], "SUCCESS", result)
        identity = result["identity"]
        self.assertEqual(identity["python_version"], sys.version.split()[0])
        with open(sys.executable, "rb") as executable:
            expected = hashlib.file_digest(executable, "sha256").hexdigest()
        self.assertEqual(identity["python_sha256"], expected)
        with open("/usr/bin/prlimit", "rb") as launcher:
            self.assertEqual(identity["launcher_sha256"], hashlib.file_digest(launcher, "sha256").hexdigest())
        for path in ("asc/dev_worker_child.py", "asc/dev_arithmetic.py"):
            self.assertEqual(identity["sources"][path], hashlib.sha256((ROOT / path).read_bytes()).hexdigest())
        controls = result["controls"]
        self.assertEqual(controls["memory_bytes"], memory)
        self.assertIs(controls["no_new_privs"], True)
        for key in ("process_creation", "filesystem", "network"):
            self.assertEqual(controls[key], "DENIED")

    def test_out_of_domain_and_out_of_encoding_range_return_no_result(self):
        data = request()
        data["capability_id"] = "math.rational.divide"
        data["arguments"]["b"] = {"type": "integer", "value": "0"}
        self.assert_failure(run_trusted(encode(data)), "ERROR", "INVALID_OPERATION")
        data["capability_id"] = "math.rational.multiply"
        data["arguments"] = {key: {"type": "integer", "value": "9" * 128} for key in ("a", "b")}
        self.assert_failure(run_trusted(encode(data)), "ERROR", "OUTPUT_LIMIT_EXCEEDED")

    def test_denied_filesystem_and_network_and_descendant_creation(self):
        data = encode(request())
        io = run_probe("io", data)
        self.assertEqual(io["status"], "SUCCESS", io)
        self.assertEqual(io["observations"]["filesystem_errno"], errno.EPERM)
        self.assertEqual(io["observations"]["network_errno"], errno.EPERM)
        tree = run_probe("descendant", data)
        self.assertEqual(tree["status"], "SUCCESS", tree)
        self.assertEqual(tree["observations"]["fork_errno"], errno.EPERM)

    def test_parent_environment_is_excluded(self):
        data = encode(request())
        # Check the actual launch arguments as well as the child-side observation:
        # clearing an inherited environment after imports would be insufficient.
        parent = {"ASC_TEST_PARENT_MARKER": "synthetic", "LD_LIBRARY_PATH": "/synthetic/absent"}
        with patch.dict(os.environ, parent), patch.object(
            dev_worker.subprocess, "Popen", wraps=dev_worker.subprocess.Popen,
        ) as launch:
            row = run_probe("environment", data)
        expected_env = {}
        if sysconfig.get_config_var("Py_ENABLE_SHARED"):
            expected_env["LD_LIBRARY_PATH"] = str(Path(sys.base_prefix) / "lib")
        self.assertEqual(launch.call_args.kwargs["env"], expected_env)
        self.assertIs(launch.call_args.kwargs["close_fds"], True)
        self.assertEqual(row["status"], "SUCCESS", row)
        self.assertEqual(row["observations"]["keys"], [])

    def test_requested_deadline_stops_synthetic_wait(self):
        deadline_ms = 300
        start = time.monotonic()
        row = run_probe("timeout", encode(request(wall_ms=deadline_ms)))
        elapsed = time.monotonic() - start
        self.assert_failure(row, "ERROR", "DEADLINE_EXCEEDED")
        self.assertGreaterEqual(elapsed, deadline_ms / 1000)
        self.assertLess(elapsed, 5.0)
        self.assert_process_group_reaped(row)

    def assert_process_group_reaped(self, row):
        worker_pid = row["usage"]["worker_pid"]
        self.assertIsInstance(worker_pid, int)
        self.assertGreater(worker_pid, 0)
        with self.assertRaises(ProcessLookupError):
            os.killpg(worker_pid, 0)
        with self.assertRaises(ChildProcessError):
            os.waitpid(worker_pid, os.WNOHANG)

    def test_budget_too_small_for_worker_bootstrap_fails_closed(self):
        # Below even a single Linux page, the fixed worker cannot install its controls.
        with patch.object(dev_worker.subprocess, "Popen") as launch:
            row = run_trusted(encode(request(memory_bytes=1)))
        launch.assert_not_called()
        self.assert_failure(row, "UNAVAILABLE", "CONTROL_UNAVAILABLE")
        self.assertFalse(row["controls"])
        self.assertIsNone(row["usage"]["worker_pid"])

    def test_memory_pressure_is_reported(self):
        row = run_probe("memory", encode(request(memory_bytes=64 * 1024 * 1024)))
        self.assert_failure(row, "ERROR", "MEMORY_LIMIT")
        self.assertIs(row["observations"]["allocation_denied"], True)
        self.assertEqual(row["controls"]["memory_bytes"], 64 * 1024 * 1024)

    def test_output_limit_stops_fixed_flood(self):
        row = run_probe("flood", encode(request()))
        self.assert_failure(row, "ERROR", "OUTPUT_LIMIT_EXCEEDED")
        self.assertLess(len(encode(row)), 65536)

    def test_cancel_during_execution_and_then_run_again(self):
        data = encode(request())
        row, acknowledged, requested = cancel_wait_probe(data)
        self.assertTrue(acknowledged, diagnostic(row))
        self.assertTrue(requested, diagnostic(row))
        self.assert_failure(row, "CANCELLED", "CANCELLED")
        self.assertTrue(row["controls"], row)
        self.assertIsNone(row["worker_request_sha256"], row)
        self.assert_process_group_reaped(row)

        followup = run_trusted(data)
        details = diagnostic(followup)
        self.assertEqual(followup["status"], "SUCCESS", details)
        self.assertEqual(followup["output"], {"type": "rational", "numerator": "-9", "denominator": "35"}, details)
        self.assertEqual(followup["worker_request_sha256"], hashlib.sha256(data).hexdigest(), details)
        self.assertEqual(followup["checks"]["mathematical"], "PASS", details)
        self.assert_process_group_reaped(followup)

    def test_failed_ready_verification_does_not_notify_the_cancellation_controller(self):
        with patch.object(dev_worker, "_validate_ready", side_effect=ContractError("invalid control")):
            row, acknowledged, requested = cancel_wait_probe(encode(request()))
        self.assert_failure(row, "ERROR", "INVALID_WORKER_RECORD")
        self.assertFalse(acknowledged)
        self.assertFalse(requested)
        self.assert_process_group_reaped(row)

    def test_pre_ready_deadline_keeps_controls_unverified_and_readback_typed(self):
        # Reproduce the zero-output deadline at the supervisor boundary. The
        # PID, bounded procfs readback, kill and reap use the actual worker.
        with patch.object(dev_worker, "_exchange", return_value=(bytearray(), "DEADLINE_EXCEEDED")):
            row, acknowledged, requested = cancel_wait_probe(encode(request()))
        self.assert_failure(row, "ERROR", "DEADLINE_EXCEEDED")
        self.assertFalse(acknowledged or requested or row["controls"])
        sample = row["usage"]["pre_ready_readback"]
        self.assertGreaterEqual(sample["Threads"], 1)
        self.assertIn(sample["State"], ("R", "S", "D", "T", "t", "Z", "X", "I"))
        self.assertLessEqual(sample.keys(), {"State", "Threads", "NoNewPrivs", "Seccomp", "Seccomp_filters",
                                            "rchar", "wchar", "syscr", "syscw", "syscall_number", "read_target", "wait_class"})
        self.assert_process_group_reaped(row)
