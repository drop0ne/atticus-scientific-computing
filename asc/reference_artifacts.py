"""Bounded reference artifact inspection; no publication or production approval.

An observed artifact hash identifies bytes, not a signature, an independent
authenticity check, a complete dataset audit, or permission to redistribute.
"""
import hashlib
import re

from .contracts import require
from .references import read_reference_catalog, reported_decimal

MAX_ARTIFACT_BYTES = 1048576
SOURCES = {
    "NIST-CODATA-2022": "https://physics.nist.gov/cuu/Constants/Table/allascii.txt",
    "PDG-RPP-2026": "https://pdg.lbl.gov/2026/mcdata/mass_width_2026.txt",
}
CODATA_ROWS = {
    "Newtonian constant of gravitation": "codata.gravitational_constant",
    "fine-structure constant": "codata.fine_structure_constant",
    "electron mass": "codata.electron_mass",
}

def _decode(raw):
    """Accept only bounded ASCII table bytes with complete final line."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_ARTIFACT_BYTES, "Invalid artifact size")
    require(raw.endswith(b"\n"), "Incomplete final line")
    require(all(c in (9, 10, 13) or 32 <= c <= 126 for c in raw), "Invalid table byte")
    lines = raw.decode("ascii").splitlines()
    require(1 <= len(lines) <= 4096 and all(len(line) <= 1024 for line in lines), "Invalid table line bounds")
    return lines

def inspect_codata(raw, catalog=None):
    """Match the three reviewed CODATA rows; do not claim full-table validation.

    Fields are separated by runs of at least two spaces, while single
    spaces group digits. Match entire quantity names and exact decimal
    values and uncertainties. Blank unit field means dimensionless here
    only for the specifically reviewed fine-structure constant.
    """
    lines = _decode(raw)
    require(any(line.strip() == "2022 CODATA adjustment" for line in lines[:8]),
            "Unexpected CODATA edition")
    require(any(re.fullmatch(r"\s*Quantity\s+Value\s+Uncertainty\s+Unit\s*", line)
                for line in lines[:12]), "Missing CODATA column header")
    catalog = read_reference_catalog() if catalog is None else catalog
    observations = {row["id"]: row for row in catalog["observations"]
                    if row["source_id"] == "NIST-CODATA-2022"}
    require(set(observations) == set(CODATA_ROWS.values()), "Missing reviewed CODATA rows")
    found = set()
    for line in lines:
        columns = re.split(r" {2,}", line.strip())
        if not columns or columns[0] not in CODATA_ROWS:
            continue
        oid = CODATA_ROWS[columns[0]]
        require(oid not in found and len(columns) in (3, 4), "Duplicate or malformed reviewed row")
        value, uncertainty = (reported_decimal(s.replace(" ", "")) for s in columns[1:3])
        unit = columns[3] if len(columns) == 4 else "1"
        row = observations[oid]
        require(value == reported_decimal(row["value"]) and
                uncertainty == reported_decimal(row["uncertainty"]["value"]) and
                unit == row["unit"], "Reviewed CODATA observation mismatch")
        require(row["uncertainty"]["kind"] == "STANDARD_UNCERTAINTY",
                "Unexpected reviewed uncertainty kind")
        found.add(oid)
    require(found == set(CODATA_ROWS.values()), "Incomplete reviewed CODATA coverage")
    return {"edition_marker": "2022 CODATA adjustment", "matched_observation_ids": sorted(found),
            "verification_scope": "THREE_REVIEWED_ROWS_ONLY", "line_count": len(lines)}

def inspect_pdg(raw):
    """Check the chosen edition/generation marker and existence of table data.

    No particle values are parsed, printed, stored or approved here.
    """
    lines = _decode(raw)
    require(any("2026 EDITION OF RPP" in line for line in lines[:5]),
            "Unexpected PDG edition")
    require(any("11-May-2026" in line for line in lines[:10]),
            "Unexpected PDG generation marker")
    data_lines = [line for line in lines if line.strip() and not line.startswith("*")]
    require(bool(data_lines), "No PDG data lines")
    require(all(re.match(r"\s*-?[0-9]+(?:\s|$)", line) is not None for line in data_lines),
            "Unexpected PDG data line")
    return {"edition_marker": "RPP 2026; generated 11-May-2026",
            "matched_observation_ids": [], "verification_scope": "HEADER_AND_DATA_PRESENCE_ONLY",
            "line_count": len(lines)}

def inspect_artifact(source_id, raw, *, expected_sha256=None, catalog=None):
    """Inspect local bytes and optionally compare an independently supplied pin.

    No source is fetched here. A first observation is not a pin comparison.
    Result includes only identity, bounded validation metadata and limitations.
    """
    require(type(source_id) is str and source_id in SOURCES, "Unsupported artifact source")
    _decode(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        require(type(expected_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", expected_sha256),
                "Invalid expected SHA-256")
        require(digest == expected_sha256, "Artifact hash mismatch")
    result = inspect_codata(raw, catalog) if source_id == "NIST-CODATA-2022" else inspect_pdg(raw)
    return {"source_id": source_id, "source_url": SOURCES[source_id],
            "sha256": digest, "byte_count": len(raw),
            "identity_status": "PIN_MATCH" if expected_sha256 is not None else "FIRST_OBSERVED_HASH",
            "source_authenticated": False, "redistribution_approved": False,
            "production_approved": False, **result}
