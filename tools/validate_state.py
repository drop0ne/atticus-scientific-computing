"""Validate ASC foundation metadata, not mathematical correctness."""
import json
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
    if set(d["required_merge_gates"]) != {"state-validation", "foundation-tests", "exact-head-ci-success", "scope-privacy-license-review"}:
        raise ValueError("Required gate mismatch")
    return {"tasks": len(tasks), "capabilities": len(caps), "candidates": len(candidates)}

if __name__ == "__main__":
    print(json.dumps({"status": "PASS", **validate()}, sort_keys=True))
