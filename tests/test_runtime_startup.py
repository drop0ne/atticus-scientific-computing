"""Regression checks for the Linux timing verifier. No native dependencies are loaded."""
import unittest

from tools.measure_runtime_startup import PINS, verify_native_sample


def fixture():
    digest = "a" * 64
    stage = dict(wall_ns=4, cpu_ns=4, minor_faults=0, major_faults=0, voluntary_switches=0,
                 involuntary_switches=0)
    stages = {name: dict(stage) for name in ("hash_0", "import_numpy", "import_scipy", "import_scipy_integrate")}
    row = {"status": "MEASURED", "package_versions": PINS, "threads_after_imports": 1,
           "loaded_blas_threads": {"fixed.so": 1}, "peak_rss_kib": 1024, "files": [
               {"role": "executable", "bytes": 20, "sha256": digest}], "stages": stages,
           "launch_to_script_ns": 2, "script_import_ns": 3, "serialize_to_reap_ns": 2, "wall_ns": 30}
    return row, {"python_sha256": digest, "libpython": {}}


class StartupVerificationTests(unittest.TestCase):
    def test_optional_kernel_counters_and_unmapped_library(self):
        row, identity = fixture()
        row["files"].append({"role": "unmapped_installed_libpython", "bytes": 10, "sha256": "b" * 64})
        row["stages"]["hash_1"] = dict(row["stages"]["hash_0"], rchar=100)
        verify_native_sample(row, identity)
        row["files"][-1]["role"] = "mapped_libpython"
        with self.assertRaises(ValueError):
            verify_native_sample(row, identity)

    def test_insufficient_elapsed_time_or_missing_import_is_rejected(self):
        row, identity = fixture()
        verify_native_sample(row, identity)
        row["wall_ns"] = 10
        with self.assertRaises(ValueError):
            verify_native_sample(row, identity)
        row["wall_ns"] = 30
        del row["stages"]["import_scipy_integrate"]
        with self.assertRaises(ValueError):
            verify_native_sample(row, identity)

    def test_too_few_bytes_and_wrong_thread_count_are_rejected(self):
        row, identity = fixture()
        row["loaded_blas_threads"]["fixed.so"] = 2
        with self.assertRaises(ValueError):
            verify_native_sample(row, identity)
        row["loaded_blas_threads"]["fixed.so"] = 1
        row["stages"]["hash_0"]["rchar"] = 19
        with self.assertRaises(ValueError):
            verify_native_sample(row, identity)
