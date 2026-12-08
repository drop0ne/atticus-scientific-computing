"""Fail-closed resource planning for ASC; no subprocess or backend execution."""
from copy import deepcopy
import json
from pathlib import Path

from .contracts import (
    MAX_WALL_TIME_MS, MAX_MEMORY_BYTES, decode_request, fields, identifier,
    require, unique_object,
)
from .registry import text_field

ROOT = Path(__file__).resolve().parents[1]
MAX_RESULT_BYTES = 65536
REQUIRED_CONTROLS = (
    "monotonic_deadline", "process_tree_containment", "hard_memory_limit",
    "bounded_output", "restricted_filesystem", "network_denial", "environment_allowlist",
)

def validate_limits(limits):
    """Check bounded positive integer ceilings without claiming enforcement."""
    fields(limits, {"wall_time_ms", "memory_bytes", "result_bytes"})
    for key, maximum in (("wall_time_ms", MAX_WALL_TIME_MS),
                         ("memory_bytes", MAX_MEMORY_BYTES),
                         ("result_bytes", MAX_RESULT_BYTES)):
        value = limits[key]
        require(type(value) is int and 0 < value <= maximum, "Invalid local resource ceiling")

def validate_policy(policy):
    """Accept only a planning policy; a policy object cannot enable execution."""
    fields(policy, {"schema_version", "policy_id", "revision", "status", "execution_enabled",
                    "enforcement_status", "ceilings", "required_controls", "scope"})
    require(type(policy["schema_version"]) is int and policy["schema_version"] == 1, "Invalid resource policy schema")
    identifier(policy["policy_id"], r"[A-Z][A-Z0-9-]{0,63}")
    identifier(policy["revision"], r"[1-9][0-9]{0,8}")
    require(policy["status"] == "PLANNING_ONLY" and policy["execution_enabled"] is False
            and policy["enforcement_status"] == "NOT_IMPLEMENTED", "Resource policy cannot enable execution")
    require(policy["required_controls"] == list(REQUIRED_CONTROLS), "Missing or changed execution controls")
    text_field(policy["scope"])
    validate_limits(policy["ceilings"])
    return deepcopy(policy)

def read_policy():
    """Load the checked-in local policy; no path or policy comes from a request."""
    with (ROOT / "state" / "resource_policy.json").open("r", encoding="utf-8") as stream:
        return validate_policy(json.load(stream, object_pairs_hook=unique_object))

def plan_resources(payload, policy=None):
    """Intersect validated request limits with local policy; never authorize work.

    A supplied policy is a local test/integration argument, not a wire field.
    The checked-in policy is the default. No control is asserted to exist.
    """
    return _plan_validated(decode_request(payload), policy)


def _plan_validated(request, policy=None):
    """Intersect a validated request with the fixed local resource ceiling."""
    policy = read_policy() if policy is None else validate_policy(policy)
    ceilings = policy["ceilings"]
    return {
        "policy_id": policy["policy_id"],
        "policy_revision": policy["revision"],
        "effective_limits": {
            "wall_time_ms": min(request["limits"]["wall_time_ms"], ceilings["wall_time_ms"]),
            "memory_bytes": min(request["limits"]["memory_bytes"], ceilings["memory_bytes"]),
            "result_bytes": ceilings["result_bytes"],
        },
        "execution_permitted": False,
        "enforcement_status": "NOT_IMPLEMENTED",
        "missing_controls": list(REQUIRED_CONTROLS),
    }
