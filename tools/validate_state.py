"""Validate ASC foundation metadata, not mathematical correctness."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK_STATES = {"OPEN", "IN_REVIEW", "PENDING_EXTERNAL_VERIFICATION", "PARTIAL", "BLOCKED", "DONE"}

def load(name, root=ROOT):
    """Read a version-1 JSON state object from the supplied project root."""
    with (root / "state" / name).open(encoding="utf-8") as stream:
        record = json.load(stream)
    if not isinstance(record, dict) or record.get("schema_version") != 1:
        raise ValueError(f"Unsupported schema: {name}")
    return record

def validate_license_observation(candidate):
    """Check evidence structure, not legal compatibility or authenticity."""
    observation = candidate.get("license_observation")
    if observation is None:
        return False
    if not isinstance(observation, dict):
        raise ValueError("Invalid license observation")
    for key in ("source_commit", "blob_sha"):
        if not isinstance(observation.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", observation[key]):
            raise ValueError("License evidence requires immutable Git hashes")
    path = observation.get("path")
    if not isinstance(path, str) or not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError("Invalid license evidence path")
    expected = f"https://github.com/{candidate['repository']}/blob/{observation['source_commit']}/{path}"
    if observation.get("url") != expected:
        raise ValueError("License evidence URL does not match pinned source")
    if observation.get("status") != "TOP_LEVEL_TEXT_REVIEWED":
        raise ValueError("Unrecognized license observation status")
    for key in ("observed_on", "observed_license_family", "limitations"):
        if not isinstance(observation.get(key), str) or not observation[key].strip():
            raise ValueError("Incomplete license observation")
    return True

def validate_runtime(root, candidates):
    """Validate the candidate runtime coverage and provisional-target boundary."""
    runtime = load("runtime.json", root)
    target = runtime.get("development_target")
    if not isinstance(target, str) or not re.fullmatch(r"3\.\d+\.\d+", target):
        raise ValueError("An exact stable Python version is required")
    if (root / ".python-version").read_text(encoding="utf-8").strip() != target:
        raise ValueError("Runtime pin mismatch")
    if runtime.get("implementation") != "CPython" or runtime.get("architecture") != "x64" or runtime.get("free_threaded") is not False or runtime.get("release_level") != "final":
        raise ValueError("Unsupported provisional interpreter profile")
    if runtime.get("target_status") != "PROVISIONAL_MAXIMUM_COMPATIBILITY_TARGET" or runtime.get("full_dependency_compatibility") != "NOT_VERIFIED" or runtime.get("approved_dependencies") != 0:
        raise ValueError("Foundation must not certify an untested dependency stack")
    observations = runtime["candidate_observations"]
    seen = [r["repository"] for r in observations]
    if len(set(seen)) != len(seen) or set(seen) != {c["repository"] for c in candidates}:
        raise ValueError("Incomplete runtime candidate coverage")
    valid = {"DECLARED_OR_WHEEL_EVIDENCE", "METADATA_PERMITS_UNCONFIRMED", "SEPARATE_RUNTIME_REQUIRED", "PLATFORM_RESOLUTION_REQUIRED"}
    if not all(r["status"] in valid and r["execution"] == "NOT_RUN" and r["source"].startswith("https://") and r["limitations"].strip() for r in observations):
        raise ValueError("Invalid candidate runtime evidence")
    return len(observations)

def validate(root=ROOT):
    """Raise ValueError for inconsistent foundation records; return counts."""
    d = load("development.json", root)
    tasks = load("tasks.json", root)["tasks"]
    caps = load("capabilities.json", root)["capabilities"]
    candidates = load("upstream.json", root)["candidates"]
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids) or not all(t["status"] in TASK_STATES for t in tasks):
        raise ValueError("Invalid or duplicate task")
    if d["next_task"] not in ids:
        raise ValueError("Unknown next task")
    if d["scientific_runtime"] is not False or caps:
        raise ValueError("Foundation must not assert callable scientific capability")
    repos = [c["repository"] for c in candidates]
    if len(set(repos)) != len(repos) or not all(c["status"] == "CANDIDATE" and c["version"] is None and c["license"] is None and c["review"] == "NOT_RUN" for c in candidates):
        raise ValueError("Invalid candidate status")
    observations = sum(validate_license_observation(c) for c in candidates)
    if not isinstance(d.get("upstream_top_level_inventory_complete"), bool):
        raise ValueError("Missing or invalid inventory completion flag")
    if d["upstream_top_level_inventory_complete"] and (not candidates or observations != len(candidates)):
        raise ValueError("Incomplete declared license inventory")
    if d.get("documentation_access_policy") != "PUBLIC_LINK_COMMENTER" or d.get("private_source_boundary") != "SEPARATE_RESTRICTED_SOURCE_RECORDS" or d.get("contribution_policy") != "PUBLIC_PROPOSALS_MAINTAINER_AUTHORIZED_WRITES":
        raise ValueError("Project disclosure or contribution policy mismatch")
    if d.get("runtime_registry") != "state/runtime.json" or d.get("runtime_compatibility_status") != "PROVISIONAL":
        raise ValueError("Runtime registry mismatch")
    runtime_count = validate_runtime(root, candidates)
    if set(d["required_merge_gates"]) != {"state-validation", "foundation-tests", "exact-head-ci-success", "scope-privacy-license-review"}:
        raise ValueError("Required gate mismatch")
    return {"tasks": len(tasks), "capabilities": len(caps), "candidates": len(candidates), "license_observations": observations, "runtime_observations": runtime_count}

if __name__ == "__main__":
    print(json.dumps({"status": "PASS", **validate()}, sort_keys=True))
