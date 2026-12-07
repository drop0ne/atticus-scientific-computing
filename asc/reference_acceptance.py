"""Reference acceptance checklist for the current reviewed-only stage."""
from .contracts import fields, require
from .registry import text_field

GATES = {"ARTIFACT_IDENTITY", "USAGE_RIGHTS", "TRANSFORMATION",
         "UNCERTAINTY_COVARIANCE", "MODEL_APPLICABILITY", "PRODUCTION_APPROVAL"}

def validate_reference_acceptance(record, catalog):
    """Require an explicit hold and next action for every source/gate."""
    fields(record, {"schema_version", "status", "production_enabled",
                    "approved_datasets", "source_gates"})
    require(type(record["schema_version"]) is int and record["schema_version"] == 1,
            "Unsupported acceptance schema")
    require(record["status"] == "REVIEW_REQUIRED" and record["production_enabled"] is False
            and record["approved_datasets"] == [], "Reference acceptance remains on hold")
    sources = {s["id"]: s for s in catalog["sources"]}
    entries = record["source_gates"]
    require(type(entries) is list and len(entries) == len(sources), "Acceptance source coverage mismatch")
    seen = set()
    for entry in entries:
        fields(entry, {"source_id", "edition", "rights_status", "raw_artifact_sha256",
                       "decision", "gates"})
        sid = entry["source_id"]
        require(type(sid) is str and sid in sources and sid not in seen, "Invalid acceptance source")
        seen.add(sid)
        source = sources[sid]
        require(entry["edition"] == source["edition"] and entry["rights_status"] == source["rights_status"]
                and entry["raw_artifact_sha256"] is None and source["raw_artifact_sha256"] is None
                and entry["decision"] == "HOLD", "Acceptance/source identity or hold mismatch")
        gates = entry["gates"]
        require(type(gates) is list and len(gates) == len(GATES), "Incomplete acceptance gates")
        ids = set()
        for gate in gates:
            fields(gate, {"id", "status", "next"})
            gid = gate["id"]
            require(type(gid) is str and gid in GATES and gid not in ids and gate["status"] == "HOLD",
                    "Invalid or promoted acceptance gate")
            ids.add(gid)
            text_field(gate["next"], 1024)
    return len(entries) * len(GATES)
