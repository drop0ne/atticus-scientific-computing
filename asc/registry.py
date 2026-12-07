"""Non-executing discovery and request preview for proposed ASC capabilities."""
from copy import deepcopy
import json
from pathlib import Path

from .contracts import (
    ContractError, MAX_ARGUMENTS, decode_request, fields, identifier,
    integer_text, require, unique_object,
)

ROOT = Path(__file__).resolve().parents[1]
CAPABILITY_ID = r"[a-z][a-z0-9_]{0,31}(?:\.[a-z][a-z0-9_]{0,31}){1,3}"
REVISION = r"[1-9][0-9]{0,8}"
EXACT_TYPES = {"integer", "rational"}
DIMENSIONS = ("mathematical", "numerical", "physical", "empirical")

def text_field(value, max_length=512):
    """Validate bounded, nonempty descriptive text, never executable code."""
    require(type(value) is str and 0 < len(value) <= max_length and bool(value.strip()), "Invalid description")
    require(not any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in value), "Invalid description characters")

def text_list(value, max_items=16, allow_empty=False):
    """Validate a bounded list of descriptions."""
    require(type(value) is list and len(value) <= max_items and (allow_empty or bool(value)), "Invalid description list")
    for item in value:
        text_field(item)

def validate_catalog(catalog, profile_ids=None):
    """Validate proposal metadata; this schema cannot represent approval."""
    fields(catalog, {"schema_version", "status", "proposals"})
    require(type(catalog["schema_version"]) is int and catalog["schema_version"] == 1 and catalog["status"] == "PROPOSALS_ONLY", "Invalid proposal catalog")
    proposals = catalog["proposals"]
    require(type(proposals) is list and 0 < len(proposals) <= 128, "Invalid proposal count")
    seen = set()
    for item in proposals:
        fields(item, {"capability_id", "revision", "title", "purpose", "domain",
                      "backend_profile", "status", "execution_enabled", "arguments",
                      "output_type", "precision", "units", "assumptions", "verification_plan"})
        identifier(item["capability_id"], CAPABILITY_ID)
        identifier(item["revision"], REVISION)
        key = (item["capability_id"], item["revision"])
        require(key not in seen, "Duplicate capability revision")
        seen.add(key)
        for name in ("title", "purpose", "domain", "backend_profile", "units"):
            text_field(item[name])
        if profile_ids is not None:
            require(item["backend_profile"] in profile_ids, "Unknown backend profile")
        require(item["status"] == "PROPOSED" and item["execution_enabled"] is False, "Proposal cannot execute")
        require(type(item["output_type"]) is str and item["output_type"] in EXACT_TYPES and item["precision"] == "exact" and item["units"] == "dimensionless", "Unsupported proposal output")
        specs = item["arguments"]
        require(type(specs) is dict and 0 < len(specs) <= MAX_ARGUMENTS, "Invalid argument descriptors")
        for name, spec in specs.items():
            identifier(name, r"[A-Za-z_][A-Za-z0-9_]{0,63}")
            fields(spec, {"types", "nonzero"})
            types = spec["types"]
            require(type(types) is list and bool(types) and all(type(t) is str and t in EXACT_TYPES for t in types) and len(set(types)) == len(types), "Invalid argument types")
            require(type(spec["nonzero"]) is bool, "Invalid domain guard")
        text_list(item["assumptions"])
        text_list(item["verification_plan"])
    return len(proposals)

def read_proposals():
    """Load the checked-in proposal catalog from the fixed repository path."""
    path = ROOT / "state" / "capability_proposals.json"
    with path.open("r", encoding="utf-8") as stream:
        catalog = json.load(stream, object_pairs_hook=unique_object)
    with (ROOT / "state" / "backend_profiles.json").open("r", encoding="utf-8") as stream:
        profiles = json.load(stream, object_pairs_hook=unique_object)
    validate_catalog(catalog, {p["id"] for p in profiles["profiles"]})
    return catalog

def discover_proposals(catalog=None):
    """Return detached, sorted proposals, never a list of callable functions."""
    if catalog is None:
        catalog = read_proposals()
    validate_catalog(catalog)
    return deepcopy(sorted(catalog["proposals"], key=lambda p: (p["capability_id"], int(p["revision"]))))

def validate_candidate_arguments(request, descriptor):
    """Check exact argument names, types and nonzero guards after decoding."""
    specs = descriptor["arguments"]
    values = request["arguments"]
    require(set(values) == set(specs), "Capability argument names disagree")
    for name, spec in specs.items():
        value = values[name]
        require(value["type"] in spec["types"], "Capability argument type disagrees")
        if spec["nonzero"]:
            component = value["value"] if value["type"] == "integer" else value["numerator"]
            require(integer_text(component) != 0, "Capability requires nonzero argument")

NONEXECUTING_ERRORS = {
    "CAPABILITY_NOT_REGISTERED": ("UNAVAILABLE", "No registered capability"),
    "CAPABILITY_REVISION_UNAVAILABLE": ("UNAVAILABLE", "No matching proposed revision"),
    "CAPABILITY_NOT_APPROVED": ("UNAVAILABLE", "Capability is proposed, not approved"),
    "DENIED_BY_POLICY": ("DENIED", "Policy denial supplied by the local caller"),
}

def validate_preview_result(result, request):
    """Reject false execution or verification claims in a preview envelope."""
    fields(result, {"schema_version", "request_id", "capability_id", "capability_revision",
                    "execution_status", "output", "error", "checks", "evidence", "limitations"})
    for key in ("schema_version", "request_id", "capability_id", "capability_revision"):
        require(result[key] == request[key], "Preview/request identity mismatch")
    fields(result["error"], {"code", "message"})
    code = result["error"]["code"]
    require(type(code) is str and code in NONEXECUTING_ERRORS, "Unknown preview error")
    status, message = NONEXECUTING_ERRORS[code]
    require(result["execution_status"] == status and result["error"]["message"] == message, "Inconsistent preview status")
    require(result["output"] is None and result["evidence"] == [], "Preview cannot contain execution output or evidence")
    fields(result["checks"], DIMENSIONS)
    require(all(value == "NOT_RUN" for value in result["checks"].values()), "Preview cannot assert a scientific check")
    text_list(result["limitations"])
    return deepcopy(result)

def preview_candidate_request(payload, catalog=None, *, policy_denied=False):
    """Validate a request and report nonavailability; never invoke a backend.

    policy_denied records an existing local decision, not an authority grant.
    False cannot authorize execution. No caller can enable execution here.
    """
    request = decode_request(payload)
    require(type(policy_denied) is bool, "Invalid local policy decision")
    if policy_denied:
        code = "DENIED_BY_POLICY"
    else:
        entries = discover_proposals(catalog)
        same_id = [p for p in entries if p["capability_id"] == request["capability_id"]]
        match = next((p for p in same_id if p["revision"] == request["capability_revision"]), None)
        if match is None:
            code = "CAPABILITY_REVISION_UNAVAILABLE" if same_id else "CAPABILITY_NOT_REGISTERED"
        else:
            validate_candidate_arguments(request, match)
            code = "CAPABILITY_NOT_APPROVED"
    status, message = NONEXECUTING_ERRORS[code]
    result = {key: request[key] for key in ("schema_version", "request_id", "capability_id", "capability_revision")}
    result.update(execution_status=status, output=None, error={"code": code, "message": message},
                  checks={key: "NOT_RUN" for key in DIMENSIONS}, evidence=[],
                  limitations=["Non-executing metadata preview only; no solver or sandbox was invoked"])
    return validate_preview_result(result, request)
