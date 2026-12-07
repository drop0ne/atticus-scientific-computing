"""Strict success-record fixtures. Validation is not execution or authentication."""
from copy import deepcopy
import hashlib
import json

from .contracts import (
    ContractError, bounded_json_int, decode_request, fields, identifier,
    reject_number, require, unique_object, validate_exact,
)
from .evidence import exact_fraction, immutable_reference, validate_check
from .registry import DIMENSIONS, discover_proposals, text_field, text_list, validate_candidate_arguments
from .resources import MAX_RESULT_BYTES, plan_resources, validate_limits

def request_digest(payload):
    """Hash exact validated wire bytes, not a normalized or semantic representation."""
    decode_request(payload)
    return hashlib.sha256(payload).hexdigest()

def decode_success_fixture(request_payload, result_payload, *, policy=None, catalog=None):
    """Validate a synthetic success envelope for a proposed scalar capability.

    Returns a detached record only if it is explicitly a synthetic fixture.
    It neither executes a capability nor verifies actual provenance, runtime,
    measurements, scientific observations, authority or sandbox enforcement.
    There is deliberately no acceptance path for production success yet.
    """
    request = decode_request(request_payload)
    plan = plan_resources(request_payload, policy)
    limit = min(MAX_RESULT_BYTES, plan["effective_limits"]["result_bytes"])
    require(type(result_payload) is bytes and 0 < len(result_payload) <= limit, "Result byte limit exceeded")
    try:
        result = json.loads(result_payload.decode("utf-8"), object_pairs_hook=unique_object,
                            parse_float=reject_number, parse_constant=reject_number,
                            parse_int=bounded_json_int)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Malformed result JSON or unsupported nesting") from exc
    fields(result, {"schema_version", "record_scope", "request_id", "capability_id",
                    "capability_revision", "request_sha256", "execution_status", "output",
                    "error", "units", "precision", "assumptions", "domain_assumptions",
                    "backend", "resources", "checks", "execution_evidence", "limitations"})
    require(result["record_scope"] == "SYNTHETIC_FIXTURE" and result["execution_status"] == "SUCCESS",
            "Only explicitly synthetic success fixtures are supported")
    require(result["error"] is None, "Success fixture cannot contain an execution error")
    for key in ("schema_version", "request_id", "capability_id", "capability_revision"):
        require(result[key] == request[key], "Result/request identity mismatch")
    require(result["request_sha256"] == request_digest(request_payload), "Result/request byte digest mismatch")
    descriptor = next((p for p in discover_proposals(catalog)
                       if p["capability_id"] == request["capability_id"]
                       and p["revision"] == request["capability_revision"]), None)
    require(descriptor is not None, "Unknown fixture capability revision")
    validate_candidate_arguments(request, descriptor)
    validate_exact(result["output"])
    require(result["output"]["type"] == descriptor["output_type"], "Wrong output type")
    require(result["units"] == descriptor["units"] and result["precision"] == request["precision"],
            "Unit or precision mismatch")
    require(result["assumptions"] == request["assumptions"]
            and result["domain_assumptions"] == descriptor["assumptions"], "Assumption mismatch")
    backend = result["backend"]
    fields(backend, {"profile_id", "runtime", "method", "source_revision", "dependencies", "provenance_status"})
    require(backend["profile_id"] == descriptor["backend_profile"], "Wrong backend profile")
    require(backend["provenance_status"] == "DECLARED_NOT_AUTHENTICATED", "Fixture cannot assert provenance")
    for key in ("runtime", "method"):
        text_field(backend[key])
    identifier(backend["source_revision"], r"[0-9a-f]{40}")
    deps = backend["dependencies"]
    require(type(deps) is list and len(deps) <= 32, "Invalid dependency identities")
    names = set()
    for dep in deps:
        fields(dep, {"name", "version", "sha256"})
        identifier(dep["name"], r"[a-z0-9][a-z0-9._-]{0,63}")
        require(dep["name"] not in names, "Duplicate dependency identity")
        names.add(dep["name"])
        text_field(dep["version"], 128)
        identifier(dep["sha256"], r"[0-9a-f]{64}")
    resources = result["resources"]
    fields(resources, {"policy_id", "policy_revision", "effective_limits", "reported_usage", "measurement_status"})
    require(resources["measurement_status"] == "SYNTHETIC_DECLARATION", "Fixture cannot assert measured enforcement")
    for key in ("policy_id", "policy_revision", "effective_limits"):
        require(resources[key] == plan[key], "Resource plan mismatch")
    validate_limits(resources["effective_limits"])
    usage = resources["reported_usage"]
    fields(usage, {"wall_time_ms", "peak_memory_bytes"})
    for key, ceiling in (("wall_time_ms", "wall_time_ms"), ("peak_memory_bytes", "memory_bytes")):
        require(type(usage[key]) is int and 0 <= usage[key] <= plan["effective_limits"][ceiling],
                "Declared resource usage outside effective ceiling")
    fields(result["checks"], DIMENSIONS)
    seen = set()
    for dimension in DIMENSIONS:
        check = validate_check(result["checks"][dimension])
        require(check["dimension"] == dimension and check["check_id"] not in seen, "Check dimension or ID mismatch")
        seen.add(check["check_id"])
        if check["status"] in {"PASS", "FAIL"}:
            require(dimension in {"mathematical", "numerical"} and check["target"] == "output_scalar",
                    "Conclusive fixture check must target mathematical/numerical scalar output")
            comparison = check["comparison"]
            require(comparison["unit"] == result["units"]
                    and exact_fraction(comparison["observed"]) == exact_fraction(result["output"]),
                    "Check observation or unit does not match output")
    evidence = result["execution_evidence"]
    require(type(evidence) is list and 0 < len(evidence) <= 32, "Fixture requires execution-evidence identities")
    for item in evidence:
        immutable_reference(item)
    text_list(result["limitations"])
    return deepcopy(result)
