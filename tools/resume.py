"""Report current Git and ASC task state without executing tasks."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.validate_state import ROOT, load, validate

def git(args):
    """Return Git output or an explicit unknown status; bounded, read-only."""
    try:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=10, check=True)
        return {"status": "OBSERVED", "value": result.stdout.strip()}
    except (OSError, subprocess.SubprocessError):
        return {"status": "UNKNOWN", "value": None}

def report():
    """Return structured resumption context; no authorization is implied."""
    counts = validate()
    state = load("development.json")
    tasks = load("tasks.json")["tasks"]
    resumption = load("resumption.json")
    construction = load("workspace_construction.json")
    next_packet = next(p for p in resumption["packets"] if p["id"] == resumption["next_packet"])
    return {"revision": git(["rev-parse", "HEAD"]), "branch": git(["rev-parse", "--abbrev-ref", "HEAD"]),
            "worktree": git(["status", "--porcelain"]), "counts": counts,
            "stage": state["stage"], "release_status": state["release_status"],
            "runtime_target": load("runtime.json")["development_target"],
            "dependency_compatibility": load("runtime.json")["full_dependency_compatibility"],
            "backend_policy": load("backend_profiles.json")["policy"],
            "execution_contract_status": state["execution_contract_status"],
            "symbolic_trial_status": load("symbolic_trial.json")["status"],
            "release_decision": load("release_acceptance.json")["decision"],
            "request_validation_status": state["request_validation_status"],
            "capability_discovery_status": state["capability_discovery_status"],
            "scientific_evidence_contract_status": state["scientific_evidence_contract_status"],
            "developer_acceptance": load("developer_acceptance.json")["decision"],
            "windows_appcontainer_scope": state["windows_appcontainer_scope"],
            "windows_python_arithmetic_scope": state["windows_python_arithmetic_scope"],
            "windows_control_trial": state["windows_control_trial"],
            "windows_network_calibration": construction["windows_network_calibration"],
            "windows_network_verification": construction["windows_network_verification"],
            "windows_default_deny_profile": construction["windows_default_deny_profile"],
            "scientific_reuse_benchmark": construction["scientific_reuse_benchmark"],
            "scientific_foundations": construction["scientific_foundations"],
            "numerical_cycle": construction["numerical_cycle"],
            "heat_benchmark": construction["heat_benchmark"],
            "spatial_heat": construction["spatial_heat"],
            "nonseparable_copula": construction["nonseparable_copula"],
            "verified_predecessor": resumption["verified_continuation"],
            "interface_statistics": construction["interface_statistics"],
            "accepted_synthetic_slices": resumption["accepted_slices"],
            "statistical_direction": resumption["supplementary_roadmap"],
            "next_statistical_proposal": load("statistical_roadmap.json")["first_trial"]["next_proposal"],
            "linux_developer_package": state["linux_developer_package"],
            "local_interface": construction["local_interface"],
            "local_capability_registry": state["local_capability_registry"],
            "developer_arithmetic_status": state["developer_arithmetic_status"],
            "result_contract_status": state["result_contract_status"],
            "resource_enforcement_status": state["resource_enforcement_status"],
            "reference_data_status": state["reference_data_status"],
            "reference_acceptance_status": load("reference_acceptance.json")["status"],
            "reference_artifact_trial_status": state["reference_artifact_trial_status"],
            "workspace_construction": {"id": construction["id"], "status": construction["status"], "path": state["workspace_construction_registry"]},
            "scientific_direction": resumption["scientific_direction"],
            "next_proposed_task": state["next_task"], "next_work_packet": next_packet,
            "checkpoint_id": resumption["checkpoint_id"], "baseline_evidence": resumption["baseline"],
            "work_packets": resumption["packets"], "outstanding_tasks": [t for t in tasks if t["status"] != "DONE"],
            "ci_evidence": "VERIFY_EXTERNALLY", "authority": "NOT_INFERRED"}

if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
