"""Exercise the archive envelope and byte-exact arithmetic replay without launching a worker."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from asc import dev_windows_default_check as check
from asc.contracts import MAX_REQUEST_BYTES
from asc.dev_windows_transport import transport_request
from tools import verify_windows_default_receipt as cli


class ReceiptReplayTests(unittest.TestCase):
    def setUp(self):
        self.checkout = Path(__file__).resolve().parents[1]
        self.revision = "1" * 40
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.file = Path(self.folder) / "measurement.json"
        self.request = Path(self.folder) / "wire.bin"
        self.enterContext(patch.object(sys, "path", sys.path.copy()))

    def sample(self, *, padded=False):
        wire = transport_request("add")
        if padded:
            wire = wire.ljust(MAX_REQUEST_BYTES, b" ")
        self.request.write_bytes(wire)
        digest = hashlib.sha256(wire).hexdigest()
        math = {"status": "PASS", "code": None, "output": {"type": "rational", "numerator": "1", "denominator": "6"},
                "worker_request_sha256": digest}
        row = {"scope": "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL", "mode": "arithmetic", "admission": "HOLD",
               "case": "add", "request_sha256": digest, "observations": {"candidate_math": math}}
        return {"scope": "WINDOWS_DEFAULT_DENY_PROFILE_MEASUREMENT", "kind": "ARITHMETIC", "section": "arithmetic",
                "schema_version": 1, "revision": self.revision, "case": "add", "padded": padded,
                "runner_sha256": hashlib.sha256((self.checkout / cli.RUNNER).read_bytes()).hexdigest(),
                "receipt": row, "assessment": {"status": "RECORDED", "errors": [], "admission": "HOLD"}}

    def run_cli(self, record, args=()):
        self.file.write_text(json.dumps(record), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main([str(self.file), *map(str, args)])
        return code, json.loads(out.getvalue())

    def test_full_record_regenerates_or_reads_identical_padded_bytes(self):
        rec = self.sample(padded=True)
        # Isolate the envelope here; keep the real independent fixture/math check.
        def check_wire(row, wire):
            self.assertEqual(check.check_candidate_math(row, wire), [])
            return deepcopy(rec["assessment"])
        with (patch.object(cli, "_clean_source"),
              patch.object(check, "assess_worker", side_effect=check_wire)):
            for args in ((), ("--request", self.request)):
                code, result = self.run_cli(rec, args)
                self.assertEqual((code, result["status"], result["request_bytes"]), (0, "VERIFIED", 16384))
                self.assertEqual(result["request_sha256"], rec["receipt"]["request_sha256"])
            wire = self.request.read_bytes()
            for altered in (wire.rstrip(b" "), wire[:-1] + b"\n", wire + b" "):
                self.request.write_bytes(altered)
                self.assertEqual(self.run_cli(rec, ("--request", self.request))[0], 1)
            bare = rec["receipt"]
            self.request.write_bytes(wire)
            self.assertEqual(self.run_cli(bare, ("--request", self.request))[0], 1)
            self.assertEqual(self.run_cli(bare, ("--revision", self.revision))[0], 1)
            self.assertEqual(self.run_cli(bare, ("--request", self.request, "--revision", self.revision))[0], 0)

    def test_saved_assessment_source_digest_and_fixture_label_tampering(self):
        baseline = self.sample()
        with (patch.object(cli, "_clean_source"),
              patch.object(check, "assess_worker", return_value=baseline["assessment"])):
            for key, value in (("runner_sha256", "f" * 64), ("revision", None), ("case", "gcd"), ("padded", True),
                               ("schema_version", True), ("kind", "SUMMARY"), ("padded", 1),
                               ("assessment", {"status": "RECORDED", "errors": [], "admission": "PASS"})):
                with self.subTest(key=key, value=value):
                    self.assertEqual(self.run_cli(baseline | {key: value})[0], 1)
            code, result = self.run_cli(baseline, ("--revision", "a" * 40))
            self.assertEqual(code, 1)
            self.assertIn("supplied revision", result["errors"][0])

    def test_real_verifier_rejects_missing_native_evidence_and_truncated_or_duplicate_json(self):
        rec = self.sample()
        with patch.object(cli, "_clean_source"):
            code, out = self.run_cli(rec)
            self.assertEqual(code, 1)
            self.assertEqual(out["assessment"]["status"], "INVALID")
            self.assertTrue(out["assessment"]["errors"])
        for content in (b'{"kind":"ARITHMETIC","kind":"ARITHMETIC"}', b'{"kind":', b'{"number":NaN}',
                        b" " * (cli.MAX_RECORD_BYTES + 1)):
            self.file.write_bytes(content)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main([str(self.file)]), 1)
            self.assertEqual(json.loads(out.getvalue())["status"], "INVALID")

    def test_checkout_must_match_recorded_sha_and_have_clean_worker_sources(self):
        for responses, passes in (((b"", b"2" * 40), False),
                                  ((b"", self.revision.encode(), b"asc/dev_arithmetic.py"), False),
                                  ((b"", self.revision.encode(), b"", b"asc/substitute.py"), False),
                                  ((b"", self.revision.encode(), b"", b""), True)):
            with self.subTest(responses=responses), patch.object(
                    cli.subprocess, "run", side_effect=[Mock(stdout=r) for r in responses]):
                if passes:
                    cli._clean_source(self.checkout, self.revision)
                else:
                    with self.assertRaises(ValueError):
                        cli._clean_source(self.checkout, self.revision)

    def test_held_worker_cannot_be_promoted_even_when_the_archived_verdict_is_also_edited(self):
        from asc.dev_windows_default_worker import _record
        rec = self.sample()
        wire = self.request.read_bytes()
        row = _record(wire, "add", "arithmetic")
        row.update(profile_status="HOLD", code="DEFAULT_PROFILE_GATES_INCOMPLETE")
        row["observations"].update(rec["receipt"]["observations"], default_network={"overall_status": "UNKNOWN"},
                                   default_filesystem={"status": "PASS", "cells": {}, "cleanup_completed": True,
                                                       "profile_roots_removed": True},
                                   resume_utc_ns=10, reaped_utc_ns=20)
        row["filter_control"] = {"cleanup_verified": True, "session_closed": True, "filters": {"ipv4": {}, "ipv6": {}},
                                 "target": {"child_sha256": "a" * 64}}
        rec["receipt"] = row
        # Isolate public result disposition from the domain-specific native validators.
        with (patch.object(cli, "_clean_source"), patch.object(check, "check_identity_and_usage", return_value=[]),
              patch("asc.dev_windows_control_filter.check_default_filter_evidence", return_value=[]),
              patch("asc.dev_windows_default_net.verify_network_evidence", return_value=[]),
              patch("asc.dev_windows_default_fs.assess_filesystem", return_value={"status": "PASS", "cells": {}})):
            rec["assessment"] = check.assess_worker(row, wire)
            self.assertEqual(self.run_cli(rec)[0], 0)
            for field, value in (("profile_status", "PASS"), ("status", "SUCCESS"), ("code", None),
                                 ("checks", {**row["checks"], "mathematical": "PASS"}),
                                 ("output", row["observations"]["candidate_math"]["output"]),
                                 ("worker_request_sha256", row["request_sha256"])):
                with self.subTest(field=field):
                    changed = deepcopy(rec)
                    changed["receipt"][field] = value
                    changed["assessment"] = check.assess_worker(changed["receipt"], wire)
                    code, result = self.run_cli(changed)
                    self.assertEqual(code, 1)
                    self.assertIn("held result differs from the observed control disposition", result["errors"])


class ArchivedEvidenceTests(unittest.TestCase):
    def test_referenced_native_evidence_preserves_its_canonical_bytes(self):
        root = Path(__file__).resolve().parents[1]
        state = json.loads((root / "state/workspace_construction.json").read_bytes())
        evidence = state["windows_default_deny_profile"]["native_evidence"]
        files = (("initial_evidence", "initial_sha256_lf"),
                 ("filter_readback_evidence", "filter_readback_sha256_lf"),
                 ("first_execution_evidence", "first_execution_sha256_lf"),
                 ("first_padded_add_receipt", "first_padded_add_sha256_lf"),
                 ("mandatory_integrity_evidence", "mandatory_integrity_sha256_lf"),
                 ("hosted_evidence", "hosted_sha256_lf"),
                 ("hosted_padded_add_receipt", "hosted_padded_add_sha256_lf"))
        for name, digest in files:
            with self.subTest(name=name):
                data = (root / evidence[name]).read_bytes().replace(b"\r\n", b"\n")
                self.assertEqual(hashlib.sha256(data).hexdigest(), evidence[digest])
