"""Portable archival round trips for the complete fixed numerical cycle."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tools.numerical_cycle import R35_FILES, R36_FILES, R37_FILES, R38_FILES
from tools.recover_numerical_checkpoint import recover


class HeatCheckpointTests(unittest.TestCase):
    def checkpoint(self, revision="R35"):
        files = {}
        inventory = {"R35": R35_FILES, "R36": R36_FILES, "R37": R37_FILES, "R38": R38_FILES}[revision]
        for name in (*inventory, "manifest.json"):
            data = name.encode("ascii")
            packed = gzip.compress(data, mtime=0)
            files[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                           "compressed_bytes": len(packed), "compressed_sha256": hashlib.sha256(packed).hexdigest(),
                           "encoding": "gzip+base64", "payload": base64.b64encode(packed).decode("ascii")}
        return {"checkpoint": "ASC-CP-20261208-" + revision, "main_commit": "a"*40,
                "scientific_evidence": {"push": {"source_revision": "a"*40, "files": files}}}

    def test_restores_each_name_and_refuses_existing_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"captures"
            source.write_text(json.dumps(self.checkpoint()))
            self.assertEqual(recover(source, "push", "a"*40, dest), 8)
            self.assertTrue(all(p.name.encode("ascii") == p.read_bytes() for p in dest.iterdir()))
            with self.assertRaises(FileExistsError):
                recover(source, "push", "a"*40, dest)

    def test_spatial_inventory_requires_every_distinct_partition(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"captures"
            archive = self.checkpoint("R36")
            source.write_text(json.dumps(archive))
            self.assertEqual(recover(source, "push", "a"*40, dest), 16)
            del archive["scientific_evidence"]["push"]["files"]["plate_time_3.json"]
            source.write_text(json.dumps(archive))
            with self.assertRaisesRegex(ValueError, "inventory"):
                recover(source, "push", "a"*40, Path(temp)/"incomplete")

    def test_interface_and_statistics_inventory(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"captures"
            archive = self.checkpoint("R37")
            source.write_text(json.dumps(archive))
            self.assertEqual(recover(source, "push", "a"*40, dest), 28)
            self.assertTrue(all((dest/name).read_bytes() == name.encode("ascii")
                                for name in ("statistics.json", "interface_homogeneous.json", "readiness.json")))

    def test_nonseparable_and_copula_partitions_are_required(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"captures"
            record = self.checkpoint("R38")
            source.write_text(json.dumps(record))
            self.assertEqual(recover(source, "push", "a"*40, dest), 37)
            files = record["scientific_evidence"]["push"]["files"]
            for name in ("copula_negative.json", "nonsep_time_3.json"):
                with self.subTest(name=name):
                    item = files.pop(name)
                    source.write_text(json.dumps(record))
                    with self.assertRaisesRegex(ValueError, "inventory"):
                        recover(source, "push", "a"*40, Path(temp)/"incomplete")
                    files[name] = item

    def test_recover_separate_package_receipt_and_reject_event_substitution(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"devkit"
            record = self.checkpoint("R38")
            for inner_revision in ("b"*40, "a"*40):
                raw = json.dumps({"schema": "ASC-DEVKIT-QUALIFICATION-1", "revision": inner_revision}).encode()
                packed = gzip.compress(raw, mtime=0)
                item = {"bytes": len(raw), "compressed_bytes": len(packed), "encoding": "gzip+base64",
                        "sha256": hashlib.sha256(raw).hexdigest(), "compressed_sha256": hashlib.sha256(packed).hexdigest(),
                        "payload": base64.b64encode(packed).decode("ascii")}
                record["devkit_evidence"] = {"push": {"source_revision": "a"*40, "files": {"qualification.json": item}}}
                source.write_text(json.dumps(record))
                if inner_revision == "b"*40:
                    with self.assertRaisesRegex(ValueError, "receipt identity"):
                        recover(source, "push", "a"*40, dest, "devkit")
                    self.assertFalse(dest.exists())
                else:
                    self.assertEqual(recover(source, "push", "a"*40, dest, "devkit"), 1)
                    self.assertEqual((dest/"qualification.json").read_bytes(), raw)

    def test_invalid_payload_or_inventory_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp)/"archive", Path(temp)/"captures"
            record = self.checkpoint()
            files = record["scientific_evidence"]["push"]["files"]
            files["heat.json"]["sha256"] = "0"*64
            source.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "original capture"):
                recover(source, "push", "a"*40, dest)
            self.assertFalse(dest.exists())
            files["../heat.json"] = files.pop("heat.json")
            source.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "inventory"):
                recover(source, "push", "a"*40, dest)
            self.assertFalse(dest.exists())
