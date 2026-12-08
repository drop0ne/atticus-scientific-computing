"""Reject incorrect chronology and unrecognized or private diagnostic fields."""
import sys
import unittest


@unittest.skipUnless(sys.platform == "linux", "Linux exact-worker diagnostic")
class ReadinessTests(unittest.TestCase):
    def test_exact_input_is_identical_to_the_original_cancellation_case(self):
        from tests.test_dev_worker import encode, request
        from tools.measure_exact_readiness import PAYLOAD
        self.assertEqual(PAYLOAD, encode(request()))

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
