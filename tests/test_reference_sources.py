"""Reference schema and factual transcription regression tests."""
import copy
from fractions import Fraction
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import ContractError
from asc.references import (read_reference_catalog, validate_reference_catalog,
                            reported_decimal, get_reference_observation, observation_digest)

class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.catalog = read_reference_catalog()

    def row(self, oid):
        return next(r for r in self.catalog["observations"] if r["id"] == oid)

    def test_catalog_counts_and_no_approval(self):
        self.assertEqual(validate_reference_catalog(self.catalog), 10)
        self.assertFalse(self.catalog["production_enabled"])
        self.assertEqual(self.catalog["verified_reference_datasets"], [])

    def test_exact_si_definition_values(self):
        expected = {"si.cs133_frequency": Fraction(9192631770),
                    "si.speed_of_light": Fraction(299792458),
                    "si.planck_constant": Fraction(662607015, 10**42),
                    "si.elementary_charge": Fraction(1602176634, 10**28),
                    "si.boltzmann_constant": Fraction(1380649, 10**29),
                    "si.avogadro_constant": Fraction(602214076 * 10**15),
                    "si.luminous_efficacy": Fraction(683)}
        for key, value in expected.items():
            row = self.row(key)
            with self.subTest(key=key):
                self.assertEqual(reported_decimal(row["value"]), value)
                self.assertEqual(row["uncertainty"], {"kind":"DEFINITION_EXACT", "value":"0"})

    def test_codata_values_and_uncertainties(self):
        expected = {"codata.gravitational_constant": (Fraction(667430,10**16), Fraction(15,10**16)),
                    "codata.fine_structure_constant": (Fraction(72973525643,10**13), Fraction(11,10**13)),
                    "codata.electron_mass": (Fraction(91093837139,10**41), Fraction(28,10**41))}
        for key, (value, uncertainty) in expected.items():
            row = self.row(key)
            with self.subTest(key=key):
                self.assertEqual(reported_decimal(row["value"]), value)
                self.assertEqual(reported_decimal(row["uncertainty"]["value"]), uncertainty)
                self.assertEqual(row["uncertainty"]["kind"], "STANDARD_UNCERTAINTY")

    def test_reported_decimal_is_bounded_exact(self):
        self.assertEqual(reported_decimal("0.001"), Fraction(1,1000))
        self.assertEqual(reported_decimal("1e-128"), Fraction(1,10**128))
        for bad in (1.0, True, "NaN", "Infinity", "1e999", "-1", "1...", "01", " 1"):
            with self.subTest(bad=bad), self.assertRaises(ContractError):
                reported_decimal(bad)

    def test_no_raw_verification_claim(self):
        self.catalog["sources"][0]["raw_artifact_sha256"] = "0"*64
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)

    def test_measured_not_exact(self):
        self.row("codata.gravitational_constant")["uncertainty"] = {"kind":"DEFINITION_EXACT","value":"0"}
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)

    def test_definition_not_measured(self):
        self.row("si.speed_of_light")["uncertainty"]["value"] = "1"
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)

    def test_wrong_source_and_missing_dimension(self):
        self.row("codata.electron_mass")["source_id"] = "BIPM-SI-2019"
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)
        self.catalog = read_reference_catalog()
        self.row("si.speed_of_light")["dimensions"].pop("T")
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)

    def test_no_pdg_observations_in_reviewed_snapshot(self):
        self.assertFalse(any(r["source_id"] == "PDG-RPP-2026" for r in self.catalog["observations"]))
        with self.assertRaises(ContractError):
            get_reference_observation("pdg.electron")

    def test_lookup_digest_and_detached_data(self):
        r = get_reference_observation("si.speed_of_light")
        self.assertEqual(r["observation_sha256"], observation_digest(r["observation"]))
        self.assertEqual(r["digest_scope"], "LOCAL_NORMALIZED_OBSERVATION_JSON")
        self.assertFalse(r["source_artifact_verified"])
        self.assertFalse(r["scientific_verification_performed"])
        r["observation"]["value"] = "1"
        self.assertEqual(get_reference_observation("si.speed_of_light")["observation"]["value"], "299792458")

    def test_rights_hold_cannot_be_removed(self):
        self.catalog["sources"][1]["rights_status"] = "FULL_REUSE_APPROVED"
        with self.assertRaises(ContractError):
            validate_reference_catalog(self.catalog)

    def test_missing_duplicate_or_promoted_observation(self):
        for change in ("missing", "duplicate", "promoted"):
            data = copy.deepcopy(self.catalog)
            if change == "missing":
                data["observations"].pop()
            elif change == "duplicate":
                data["observations"][-1] = copy.deepcopy(data["observations"][0])
            else:
                data["observations"][0]["status"] = "APPROVED"
            with self.subTest(change=change), self.assertRaises(ContractError):
                validate_reference_catalog(data)
