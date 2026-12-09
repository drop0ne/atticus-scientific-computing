"""Reject incorrect chronology and unrecognized or private diagnostic fields."""
import sys
import unittest


@unittest.skipUnless(sys.platform == "linux", "Linux exact-worker diagnostic")
class ReadinessTests(unittest.TestCase):
    def test_exact_input_is_identical_to_the_original_cancellation_case(self):
        from tests.test_dev_worker import encode, request
        from tools.measure_exact_readiness import PAYLOAD
        self.assertEqual(PAYLOAD, encode(request()))

    def test_eager_observer_source_closure(self):
        # Inspect a fresh process so unrelated unittest imports cannot enter the observed set.
        from pathlib import Path
        import subprocess

        root = Path(__file__).resolve().parents[1]
        code = """
import sys
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root))
from tools.measure_exact_readiness import SOURCES
files = {str(Path(m.__file__).relative_to(root)) for m in sys.modules.copy().values()
         if getattr(m, '__file__', None) and Path(m.__file__).is_relative_to(root)}
assert not files.difference(SOURCES), sorted(files.difference(SOURCES))
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code], cwd=root, check=True)

    def test_observations_must_be_bounded_and_precede_acknowledgement(self):
        from tools.measure_exact_readiness import check_samples
        sample = {"elapsed_ns": 10, "metrics": {"State": "D", "syscall_number": 0,
                                                "read_target": "CPYTHON_SHARED_LIBRARY"}}
        check_samples([sample], 1, 10)
        for rows in ([], [sample, sample], [{**sample, "elapsed_ns": 11}],
                     [{**sample, "elapsed_ns": 1}], [{**sample, "metrics": {"read_target": "local/path"}}],
                     [{**sample, "metrics": {"read_target": "UNKNOWN", "syscall_number": 1}}],
                     [{**sample, "metrics": {"scheduler_cpu_ns": True}}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                check_samples(rows, 1, 10)

    def test_cleanup_failure_preserves_cancellation_and_prevents_recovery(self):
        from unittest.mock import patch
        from tools import measure_exact_readiness as probe

        def stopped(payload, *, on_acknowledged, on_launch, on_requested):
            on_launch(17)
            return {"usage": {"worker_pid": 17}, "output": None}, False, False

        with (patch.object(probe, "cancel_wait_probe", side_effect=stopped) as cancel,
              patch.object(probe, "cleanup_observations", return_value={"worker_reaped": True, "process_group_absent": False}),
              patch.object(probe.dev_worker, "run_trusted") as recovery):
            rows = probe.measure_block()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["stop_disposition"], "HOLD_CLEANUP_FAILURE")
        self.assertEqual(rows[0]["cancelled"]["usage"]["worker_pid"], 17)
        self.assertIsNone(rows[0]["recovery"])
        cancel.assert_called_once()
        recovery.assert_not_called()

    def test_lost_pid_or_wrong_output_stops_remaining_trials(self):
        from unittest.mock import patch
        from tools import measure_exact_readiness as probe
        for observed, pid, result, disposition in ((18, 19, None, "HOLD_PROCESS_IDENTITY"),
                                                    (20, 20, 42, "HOLD_UNEXPECTED_OUTPUT")):
            def stopped(payload, *, on_acknowledged, on_launch, on_requested):
                on_launch(observed)
                return {"usage": {"worker_pid": pid}, "output": result}, False, False
            with (self.subTest(disposition=disposition),
                  patch.object(probe, "cancel_wait_probe", side_effect=stopped),
                  patch.object(probe, "cleanup_observations", return_value=probe.CLEAN),
                  patch.object(probe.dev_worker, "run_trusted") as recovery):
                rows = probe.measure_block()
                self.assertEqual([row["stop_disposition"] for row in rows], [disposition])
                recovery.assert_not_called()
