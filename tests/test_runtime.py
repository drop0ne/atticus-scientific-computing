"""Synthetic tests of exact runtime matching, independent of host interpreter."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_runtime import verify_runtime
from validate_state import load

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.target = load("runtime.json")
        self.observed = {
            "implementation": "CPython",
            "version": self.target["development_target"],
            "release_level": "final",
            "architecture": "x64",
            "free_threaded": False,
        }

    def test_exact_runtime_is_not_dependency_certification(self):
        self.assertEqual(verify_runtime(self.observed, self.target)["dependency_compatibility"], "NOT_VERIFIED")

    def test_wrong_patch(self):
        self.observed["version"] = "3.14.9"
        with self.assertRaises(ValueError):
            verify_runtime(self.observed, self.target)

    def test_free_threaded_rejected(self):
        self.observed["free_threaded"] = True
        with self.assertRaises(ValueError):
            verify_runtime(self.observed, self.target)

    def test_wrong_architecture(self):
        self.observed["architecture"] = "arm64"
        with self.assertRaises(ValueError):
            verify_runtime(self.observed, self.target)

    def test_prerelease_rejected(self):
        self.observed["release_level"] = "candidate"
        with self.assertRaises(ValueError):
            verify_runtime(self.observed, self.target)
