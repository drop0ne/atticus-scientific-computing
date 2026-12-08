"""Offline artifact parser and byte-identity regression tests."""
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.reference_artifacts import MAX_ARTIFACT_BYTES, inspect_artifact

def codata_fixture():
    # Independently authored minimal format fixture; not the upstream table.
    return (b"2022 CODATA adjustment\n\n"
            b"Quantity  Value  Uncertainty  Unit\n"
            b"Newtonian constant of gravitation  6.674 30 e-11  0.000 15 e-11  m^3 kg^-1 s^-2\n"
            b"fine-structure constant  7.297 352 5643 e-3  0.000 000 0011 e-3\n"
            b"electron mass  9.109 383 7139 e-31  0.000 000 0028 e-31  kg\n"
            b"electron mass in u  1  1  u\n")

def pdg_fixture():
    # Synthetic row content; header format is sufficient for this trial.
    return (b"* 2026 EDITION OF RPP\n"
            b"* Generated 11-May-2026\n"
            b"  12345  synthetic-only\n")

class ArtifactTests(unittest.TestCase):
    def test_first_hash_and_three_rows(self):
        raw = codata_fixture()
        result = inspect_artifact("NIST-CODATA-2022", raw)
        self.assertEqual(result["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["byte_count"], len(raw))
        self.assertEqual(len(result["matched_observation_ids"]), 3)
        self.assertEqual(result["identity_status"], "FIRST_OBSERVED_HASH")
        self.assertFalse(result["source_authenticated"])
        self.assertFalse(result["production_approved"])
        self.assertFalse(result["redistribution_approved"])

    def test_pin_match_and_exact_byte_mismatch(self):
        raw = codata_fixture()
        pin = hashlib.sha256(raw).hexdigest()
        self.assertEqual(inspect_artifact("NIST-CODATA-2022", raw, expected_sha256=pin)["identity_status"], "PIN_MATCH")
        with self.assertRaises(ContractError):
            inspect_artifact("NIST-CODATA-2022", raw+b"\n", expected_sha256=pin)

    def test_wrong_edition_header_and_missing_rows(self):
        raw = codata_fixture()
        for malformed in (raw.replace(b"2022", b"2018", 1),
                          raw.replace(b"Quantity  Value", b"Other  Value"),
                          raw.replace(b"electron mass  ", b"other mass  ", 1)):
            with self.subTest(case=malformed[:50]), self.assertRaises(ContractError):
                inspect_artifact("NIST-CODATA-2022", malformed)

    def test_reviewed_value_uncertainty_unit_mismatch(self):
        raw = codata_fixture()
        for a,b in ((b"6.674 30",b"6.674 31"),(b"0.000 15",b"0.000 16"),
                    (b"m^3 kg^-1 s^-2",b"m^3 kg^-1 s^-1")):
            with self.subTest(field=a), self.assertRaises(ContractError):
                inspect_artifact("NIST-CODATA-2022", raw.replace(a,b))

    def test_duplicate_reviewed_row(self):
        raw = codata_fixture()
        with self.assertRaises(ContractError):
            inspect_artifact("NIST-CODATA-2022", raw+raw.splitlines()[3]+b"\n")

    def test_pdg_metadata_only(self):
        r = inspect_artifact("PDG-RPP-2026", pdg_fixture())
        self.assertEqual(r["verification_scope"], "HEADER_AND_DATA_PRESENCE_ONLY")
        self.assertEqual(r["matched_observation_ids"], [])
        self.assertFalse(r["production_approved"])

    def test_pdg_wrong_date_or_missing_payload(self):
        raw = pdg_fixture()
        for invalid in (raw.replace(b"11-May",b"12-May"), raw.replace(b"2026 EDITION",b"2024 EDITION"),
                        b"\n".join(raw.splitlines()[:2])+b"\n"):
            with self.subTest(case=invalid), self.assertRaises(ContractError):
                inspect_artifact("PDG-RPP-2026", invalid)

    def test_invalid_bytes_and_size(self):
        for raw in (b"", b"\xff\n", b"<html>\n", codata_fixture()[:-1],
                    b"x"*MAX_ARTIFACT_BYTES+b"\n"):
            with self.subTest(size=len(raw)), self.assertRaises(ContractError):
                inspect_artifact("NIST-CODATA-2022", raw)

    def test_unknown_source_and_invalid_pin(self):
        with self.assertRaises(ContractError):
            inspect_artifact("https://example.invalid", codata_fixture())
        with self.assertRaises(ContractError):
            inspect_artifact("NIST-CODATA-2022", codata_fixture(), expected_sha256="latest")
