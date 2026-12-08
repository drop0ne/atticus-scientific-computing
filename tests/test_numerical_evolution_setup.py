"""Portable, dependency-free integrity tests for the fixed two-wheel profile."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from tools import prepare_numerical_evolution as setup


class NumericalEvolutionSetupTests(unittest.TestCase):
    def record(self):
        artifacts = setup.reviewed_artifacts()
        expected = {n: a["version"] for n, a in artifacts.items()}
        return {"schema": setup.SCHEMA, "status": "PASS", "revision": "0" * 40,
                "sources_clean": False, "sources": setup.checked_inputs(artifacts),
                "manifest_sha256": setup.REVIEW_HASH, "artifacts": setup.artifact_bindings(artifacts),
                "acquisition": "EXACT_LOCAL_WHEELS", "system": "Linux", "glibc": "2.27", "preparation_ns": 1,
                "runtime": {"implementation": "CPython", "version": "3.14.10", "architecture": "x64",
                            "release_level": "final", "free_threaded": False, "status": "PASS",
                            "dependency_compatibility": "NOT_VERIFIED"},
                "observed": {"versions": {"pip": "26.0", **expected}, "solve_ivp_import": True,
                             "source_revisions": {n: a["source_revision_reported_by_wheel"] for n, a in artifacts.items()},
                             "threads_after_import": 1, "loaded_blas": sorted(Path(member).name
                                 for a in artifacts.values() for member in a["bundled_native_libraries"]
                                 if "openblas" in member)}}

    def test_offline_checks_consistency_and_preserves_unknown_authenticity(self):
        record = self.record()
        self.assertEqual(setup.verify(record)["execution_authenticity"], "UNKNOWN")
        for path, value in ((("artifacts", "scipy", "bytes"), 35329183.0),
                            (("artifacts", "scipy", "provenance_sha256"), "0" * 64),
                            (("observed", "versions", "numpy"), "2.0.0"),
                            (("observed", "threads_after_import"), True),
                            (("observed", "loaded_blas"), []), (("glibc",), "2.24")):
            with self.subTest(path=path):
                bad = deepcopy(record)
                parent = bad
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                with self.assertRaises(ValueError):
                    setup.verify(bad)

    def test_replay_rejects_ambiguous_and_oversized_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "receipt"
            for data in (b'{"x":1,"x":2}', b'{"x":NaN}', b' ' * 65537):
                file.write_bytes(data)
                with self.assertRaises(ValueError):
                    setup.replay_file(file)

    def test_incorrect_wheel_rejected_before_opening_archive(self):
        artifact = setup.reviewed_artifacts()["scipy"]
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / artifact["filename"]
            file.write_bytes(b"truncated")
            with self.assertRaisesRegex(ValueError, "wheel identity mismatch"):
                setup.inspect(file, artifact)
