"""Offline wheel format, scope, reproducibility and shared fixture regressions."""
import base64
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from asc import local, reviewed_requests
from asc import dev_windows_transport as transport
from tools import build_linux_devkit as builder
from tools.verify_linux_devkit import verify


class LinuxDevkitTests(unittest.TestCase):
    def test_determinism_source_and_record(self):
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=builder.ROOT, text=True).strip()
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            a, ai = builder.build(sha, Path(first))
            b, bi = builder.build(sha, Path(second))
            self.assertEqual(ai, bi)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                builder.build(sha, Path(first))
            with zipfile.ZipFile(a) as w:
                names = w.namelist()
                self.assertEqual(names, sorted(set(names)))
                self.assertEqual(w.read(builder.NAME + ".pth"), (builder.PRIVATE + "\n").encode())
                self.assertFalse(any(name.endswith((".so", ".dll", ".exe")) for name in names))
                info = next(name.split("/")[0] for name in names if name.endswith("/RECORD"))
                inventory = json.loads(w.read(info + "/asc-inventory.json"))
                self.assertEqual(inventory["source_commit"], sha)
                self.assertEqual(set(builder.FILES), set(inventory["source_sha256"]))
                for src, digest in inventory["source_sha256"].items():
                    dest = f"{info}/licenses/{src}" if src in ("LICENSE", "NOTICE") else f"{builder.PRIVATE}/{src}"
                    self.assertEqual(hashlib.sha256(w.read(dest)).hexdigest(), digest)
                rows = list(csv.reader(io.StringIO(w.read(info + "/RECORD").decode())))
                self.assertEqual({r[0] for r in rows}, set(names))
                for name, digest, size in rows:
                    if name.endswith("/RECORD"):
                        self.assertEqual((digest, size), ("", ""))
                    else:
                        data = w.read(name)
                        code = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
                        self.assertEqual((digest, int(size)), ("sha256=" + code, len(data)))

    def test_shared_public_requests_and_revision_bounds(self):
        for name in reviewed_requests.CASES:
            self.assertEqual(local.make_reviewed_request(name), transport.transport_request(name))
        for revision in ["HEAD", "--all", "abc", "0" * 41]:
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                builder.from_commit(revision)

    def test_original_installed_receipt_and_falsifications(self):
        original = json.loads((builder.ROOT / "evidence/linux_exact_devkit_001/debian_userland.json").read_bytes())
        revision = "0cd416a66d24f1830eb6ec5f007b22058e17233f"
        self.assertEqual(verify(original, revision)["contracts"], 21)
        for attr, target, wrong in [
            (("wheel",), "sha256", "0" * 64),
            (("smoke", "cases", 1, "receipt", "identity", "sources"), "asc/dev_worker.py", "0" * 64),
            (("smoke", "cases", 2, "receipt"), "worker_request_sha256", "0" * 64),
            (("smoke", "cases", 3, "receipt", "controls"), "network", "ALLOWED"),
        ]:
            record = copy.deepcopy(original)
            node = record
            for key in attr:
                node = node[key]
            node[target] = wrong
            with self.subTest(target=target), self.assertRaises(ValueError):
                verify(record, revision)
