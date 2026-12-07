"""Reviewed reference observations; no approved dataset or production verification.

Decimal strings encode the reported number exactly, not the physical
quantity's unknown true value. No network access or external data is loaded.
"""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re

from .contracts import fields, identifier, require, unique_object
from .registry import text_field
from .verification import dimension_vector

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {"BIPM-SI-2019": ("SOURCE_FACTS_REVIEWED", "FACTUAL_VALUES_ONLY"),
           "NIST-CODATA-2022": ("SOURCE_FACTS_REVIEWED", "FULL_DATASET_RIGHTS_HOLD"),
           "PDG-RPP-2026": ("METADATA_REVIEWED", "ARTIFACT_SPECIFIC_REVIEW_PENDING")}
SI_IDS = {"si.cs133_frequency", "si.speed_of_light", "si.planck_constant",
          "si.elementary_charge", "si.boltzmann_constant", "si.avogadro_constant",
          "si.luminous_efficacy"}
CODATA_IDS = {"codata.gravitational_constant", "codata.fine_structure_constant",
              "codata.electron_mass"}

def reported_decimal(value):
    """Parse bounded finite nonnegative ASCII decimal text without rounding."""
    require(type(value) is str and len(value) <= 80, "Invalid decimal text")
    match = re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:e(-?(?:0|[1-9][0-9]{0,2})))?", value)
    require(match is not None, "Unsupported reported decimal encoding")
    exponent = int(match.group(1) or "0")
    require(-128 <= exponent <= 128, "Decimal exponent exceeds bound")
    return Fraction(Decimal(value))

def validate_reference_catalog(catalog):
    """Validate the reviewed-transcription schema, not upstream authenticity."""
    fields(catalog, {"schema_version", "reviewed_on", "status", "production_enabled",
                     "verified_reference_datasets", "sources", "observations"})
    require(type(catalog["schema_version"]) is int and catalog["schema_version"] == 1, "Unsupported catalog schema")
    identifier(catalog["reviewed_on"], r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    require(catalog["status"] == "REVIEWED_TRANSCRIPTIONS_ONLY"
            and catalog["production_enabled"] is False
            and catalog["verified_reference_datasets"] == [], "Reference approval not implemented")
    sources = catalog["sources"]
    require(type(sources) is list and len(sources) == len(SOURCES), "Source coverage mismatch")
    seen = set()
    for source in sources:
        fields(source, {"id", "publisher", "edition", "source_url", "supporting_url",
                        "artifact_url", "raw_artifact_sha256", "source_bytes_status",
                        "review_status", "rights_status", "rights_notes", "scope"})
        sid = source["id"]
        require(type(sid) is str and sid in SOURCES and sid not in seen, "Unknown or repeated reference source")
        seen.add(sid)
        require((source["review_status"], source["rights_status"]) == SOURCES[sid], "Source review status mismatch")
        require(source["raw_artifact_sha256"] is None and source["source_bytes_status"] == "NOT_VERIFIED",
                "Raw artifact verification is absent")
        for key in ("publisher", "edition", "rights_notes", "scope"):
            text_field(source[key], 1024)
        for key in ("source_url", "supporting_url", "artifact_url"):
            text_field(source[key], 1024)
            require(source[key].startswith("https://"), "HTTPS source identity required")
    observations = catalog["observations"]
    require(type(observations) is list and len(observations) == len(SI_IDS | CODATA_IDS), "Observation coverage mismatch")
    ids = set()
    for row in observations:
        fields(row, {"id", "source_id", "name", "symbol", "value", "uncertainty",
                     "unit", "dimensions", "regime", "status"})
        oid = row["id"]
        require(type(oid) is str and oid in SI_IDS | CODATA_IDS and oid not in ids, "Unknown or repeated observation")
        ids.add(oid)
        require(row["status"] == "REVIEWED_TRANSCRIPTION_ONLY", "Observation cannot be promoted")
        for key in ("name", "symbol", "unit", "regime"):
            text_field(row[key])
        require(reported_decimal(row["value"]) > 0, "Expected positive reported constant")
        dimension_vector(row["dimensions"])
        uncertainty = row["uncertainty"]
        fields(uncertainty, {"kind", "value"})
        u = reported_decimal(uncertainty["value"])
        if oid in SI_IDS:
            require(row["source_id"] == "BIPM-SI-2019" and uncertainty["kind"] == "DEFINITION_EXACT" and u == 0,
                    "SI defining constant must carry exact definition")
        else:
            require(row["source_id"] == "NIST-CODATA-2022"
                    and uncertainty["kind"] == "STANDARD_UNCERTAINTY" and u > 0,
                    "CODATA observation must retain standard uncertainty")
    require(seen == set(SOURCES) and ids == SI_IDS | CODATA_IDS, "Incomplete reviewed reference coverage")
    return len(observations)

def read_reference_catalog():
    """Load the fixed checked-in catalog; no caller-supplied path or fetch."""
    with (ROOT / "state" / "reference_sources.json").open(encoding="utf-8") as stream:
        catalog = json.load(stream, object_pairs_hook=unique_object)
    validate_reference_catalog(catalog)
    return catalog

def observation_digest(row):
    """Identity of local normalized observation JSON, NOT source artifact bytes."""
    raw = json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                     allow_nan=False).encode("ascii")
    return hashlib.sha256(raw).hexdigest()

def get_reference_observation(observation_id):
    """Return detached reviewed facts with explicit nonapproval/provenance status."""
    catalog = read_reference_catalog()
    row = next((r for r in catalog["observations"] if r["id"] == observation_id), None)
    require(row is not None, "No reviewed observation with that ID")
    source = next(s for s in catalog["sources"] if s["id"] == row["source_id"])
    return {"observation": deepcopy(row), "source": deepcopy(source),
            "observation_sha256": observation_digest(row),
            "digest_scope": "LOCAL_NORMALIZED_OBSERVATION_JSON",
            "production_enabled": False, "source_artifact_verified": False,
            "scientific_verification_performed": False}
