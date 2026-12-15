"""Reading guide regression controls."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from tools.validate_index import check_paths, check_rows, validate_index

ROOT = Path(__file__).resolve().parents[1]
DOC = json.loads((ROOT / "state/documentation.json").read_bytes())
TEXT = (ROOT / DOC["current_index"]).read_text(encoding="utf-8")
A = "[README.md](../README.md)"
B = "[docs/PROJECT_STATUS.md](../docs/PROJECT_STATUS.md)"


class SourceIndex(unittest.TestCase):
    def reject(self, old, new):
        change = TEXT.replace(old, new, 1)
        self.assertNotEqual(change, TEXT)
        with self.assertRaises(ValueError):
            check_rows(change, DOC["sections"])

    def test_exact(self):
        validate_index(ROOT, DOC)
        with self.assertRaises(ValueError):
            validate_index(ROOT, {**DOC, "additional_sources": DOC["additional_sources"][:-1]})

    def test_loss_or_substitution(self):
        self.reject(A + " · ", "")
        self.reject(A, "[LICENSE](../LICENSE)")
        self.reject("00 — Current entry point", "00 — Entry")
        self.reject("README.md]", "manual]")

    def test_ordering_and_placement(self):
        self.reject(A + " · " + B, B + " · " + A)
        start = TEXT.index(A)
        end = TEXT.index(B, TEXT.index("| 01 —"))
        block = TEXT[start:end]
        self.reject(block, block[len(A + " · "):] + A + " · ")

    def test_duplicates(self):
        self.reject(A, A + " · " + A)
        self.reject("01 —", "00 —")
        self.reject("| 00 —", "| 00 — Current entry point | " + A + " |\n| 00 —")

    def test_malformed(self):
        for change in (A[:-1], A + " | extra", A + "\n", A + " <!--", ""):
            self.reject(A, change)
        self.reject("| --- | --- |", "")

    def test_destinations(self):
        for path in ("../LICENSE", "/README.md", "docs/../README.md", "docs//a",
                     "https://example.org/README.md", r"..\README.md", "%2e%2e/x", "missing.md"):
            self.reject(A, f"[README.md](../{path})")
            with self.assertRaises(ValueError):
                check_paths(ROOT, {path})
        self.reject(A, "[README.md](https://example.org/README.md)")
        with patch.object(Path, "exists", return_value=True), \
                patch("tools.validate_index.subprocess.check_output", return_value=b"LICENSE\0"):
            with self.assertRaisesRegex(ValueError, "Untracked"):
                check_paths(ROOT, {"README.md"})
