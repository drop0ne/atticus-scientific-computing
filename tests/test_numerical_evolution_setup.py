"""Portable, dependency-free integrity tests for the fixed two-wheel profile."""
from copy import deepcopy
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from tools import prepare_numerical_evolution as setup


class NumericalEvolutionSetupTests(unittest.TestCase):
    def record(self):
        artifacts = setup.reviewed_artifacts()
        expected = {n: a["version"] for n, a in artifacts.items()}
        installation = {"packages": {n: a["installed_inventory"] for n, a in artifacts.items()},
                        "runtime_binaries": {"executable_sha256": "1" * 64, "libpython_sha256": {}}}
        return {"installation": installation, "schema": setup.SCHEMA, "status": "PASS", "revision": "0" * 40,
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
                            (("observed", "loaded_blas"), []), (("glibc",), "2.24"),
                            (("installation", "packages", "scipy", "sha256"), "a" * 64),
                            (("installation", "runtime_binaries", "executable_sha256"), "unbound")):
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

    def test_substituted_scientific_library_and_undeclared_import_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            site = Path(directory)
            a = {"name": "model", "version": "1"}
            names = ("model/__init__.py", "model.libs/native.so", "model-1.dist-info/METADATA")
            expected = {}
            for name in names:
                path = site / name
                path.parent.mkdir()
                path.write_bytes(b"original")
                expected[name] = setup.sha(b"original")
            a["installed_inventory"] = setup.inventory_record(expected, len(names) * 8)
            self.assertEqual(setup.installed_inventory(site, a), a["installed_inventory"])
            for name in names[:2]:
                path = site / name
                path.write_bytes(b"modified")
                with self.assertRaises(ValueError):
                    setup.installed_inventory(site, a)
                path.write_bytes(b"original")
            (site / "model/extra_import.py").write_bytes(b"")
            with self.assertRaises(ValueError):
                setup.installed_inventory(site, a)

    def test_live_check_rejects_unrelated_selected_environment(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt"
            path.write_text(json.dumps(self.record()))
            with patch.object(setup, "check_environment", return_value={"packages": {}}):
                with self.assertRaisesRegex(ValueError, "selected interpreter"):
                    setup.replay_file(path, python=Path("different/bin/python"))

    def test_incorrect_wheel_rejected_before_opening_archive(self):
        artifact = setup.reviewed_artifacts()["scipy"]
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / artifact["filename"]
            file.write_bytes(b"truncated")
            with self.assertRaisesRegex(ValueError, "wheel identity mismatch"):
                setup.inspect(file, artifact)
