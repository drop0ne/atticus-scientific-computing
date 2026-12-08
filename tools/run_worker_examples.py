"""Reproduce supervised arithmetic and resource controls with fixed synthetic inputs."""
import errno
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.dev_worker import run_probe, run_trusted
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_arithmetic_examples import EXAMPLES, example_payload, rational
from validate_state import load
from worker_cancellation import cancel_wait_probe, diagnostic


def profile_index(profiles, row):
    """Store common runtime identities and OS controls once per receipt."""
    controls = dict(row["controls"])
    if "environment_keys" in controls:
        keys = controls.pop("environment_keys")
        controls["environment_key_count"] = len(keys) if type(keys) is list else None
    profile = {"identity": row["identity"], "controls": controls}
    if profile not in profiles:
        profiles.append(profile)
    return profiles.index(profile)


def cleanup_observations(pid):
    """Check that the launched group is absent and the parent already reaped the worker."""
    observations = {"process_group_absent": False, "worker_reaped": False}
    if type(pid) is not int or pid <= 0:
        return observations
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        observations["process_group_absent"] = True
    try:
        os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError:
        observations["worker_reaped"] = True
    return observations


def probe_examples(profiles):
    """Exercise the fixed Linux control workloads; preserve bounded expected and observed data."""
    outcomes = {
        "io": ("SUCCESS", None, {"filesystem_errno": errno.EPERM, "network_errno": errno.EPERM}),
        "descendant": ("SUCCESS", None, {"fork_errno": errno.EPERM}),
        "environment": ("SUCCESS", None, {"key_count": 0}),
        "memory": ("ERROR", "MEMORY_LIMIT", {"allocation_denied": True}),
        "flood": ("ERROR", "OUTPUT_LIMIT_EXCEEDED", {"pipe_ceiling_exceeded": True}),
        "timeout": ("ERROR", "DEADLINE_EXCEEDED", {"deadline_reached": True,
                                                   "process_group_absent": True, "worker_reaped": True}),
        "cancel": ("CANCELLED", "CANCELLED", {"cancel_requested": True, "input_acknowledged": True,
                                              "process_group_absent": True, "worker_reaped": True}),
    }
    examples = []
    for name, (expected_status, expected_code, expected_observations) in outcomes.items():
        budget_ms = 2000 if name == "timeout" else 5000
        payload = example_payload(*EXAMPLES[0][:3], wall_time_ms=budget_ms)
        digest = hashlib.sha256(payload).hexdigest()
        workload = "timeout" if name == "cancel" else name
        if name == "cancel":
            row, acknowledged, requested = cancel_wait_probe(payload)
        else:
            row = run_probe(workload, payload)
        usage = row["usage"]
        actual = row["observations"]
        observations = {}
        if name == "environment":
            # The receipt needs only the count, even if a control regresses.
            keys = actual.get("keys")
            observations = {"key_count": len(keys) if isinstance(keys, list) else None}
        elif name == "flood":
            total = usage["stdout_bytes"] + usage["stderr_bytes"]
            observations = {"pipe_ceiling_exceeded": total > row["limits"]["result_bytes"]}
        elif name in ("timeout", "cancel"):
            observations = cleanup_observations(usage["worker_pid"])
            if name == "timeout":
                observations["deadline_reached"] = (usage["wall_ns"] or 0) >= budget_ms * 1_000_000
            else:
                observations.update(cancel_requested=requested, input_acknowledged=acknowledged)
        else:
            for key, expected_value in expected_observations.items():
                observed = actual.get(key)
                observations[key] = observed if type(observed) is type(expected_value) else None
        # Killed workers have no terminal reply carrying a child-side digest.
        expected_worker_digest = None if name in ("timeout", "cancel", "flood") else digest
        passed = (
            row["status"] == expected_status and row["code"] == expected_code
            and observations == expected_observations and row["request_sha256"] == digest
            and row["worker_request_sha256"] == expected_worker_digest
            and row["probe"] == workload and row["output"] is None
            and bool(row["identity"]) and bool(row["controls"])
            and (usage["wall_ns"] or 0) > 0 and (usage["peak_rss_bytes"] or 0) > 0
        )
        examples.append({
            "probe": name, "worker_probe": row["probe"], "request_utf8": payload.decode("utf-8"),
            "request_sha256": digest, "worker_request_sha256": row["worker_request_sha256"],
            "profile_index": profile_index(profiles, row), "limits": row["limits"], "usage": usage,
            "expected_status": expected_status, "worker_status": row["status"],
            "expected_code": expected_code, "worker_code": row["code"],
            "expected_observations": expected_observations, "observations": observations,
            "criterion_status": "PASS" if passed else "FAIL",
        })
    return examples


def cancellation_reuse(profiles):
    """Measure five separate cancellation and fresh-computation pairs at the original test limits."""
    payload = example_payload("math.rational.add", rational(1, 7), rational(-2, 5), wall_time_ms=3000)
    expected = rational(-9, 35)
    digest = hashlib.sha256(payload).hexdigest()
    pairs = []
    for iteration in range(1, 6):
        stopped, acknowledged, requested = cancel_wait_probe(payload)
        stopped_cleanup = cleanup_observations(stopped["usage"]["worker_pid"])
        followup = run_trusted(payload)
        followup_cleanup = cleanup_observations(followup["usage"]["worker_pid"])
        records = []
        for row, cleanup in ((stopped, stopped_cleanup), (followup, followup_cleanup)):
            records.append({**diagnostic(row), "cleanup": cleanup, "profile_index": profile_index(profiles, row)})
        passed = (
            acknowledged and requested and stopped["status"] == "CANCELLED" and stopped["code"] == "CANCELLED"
            and stopped["output"] is None and stopped["worker_request_sha256"] is None
            and set(stopped["checks"].values()) == {"NOT_RUN"}
            and followup["status"] == "SUCCESS" and followup["code"] is None
            and followup["output"] == expected and followup["worker_request_sha256"] == digest
            and followup["checks"]["mathematical"] == "PASS" and followup["usage"]["exit_code"] == 0
            and all(stopped_cleanup.values()) and all(followup_cleanup.values())
            and all(row["request_sha256"] == digest and row["controls"] and row["identity"]
                    and (row["usage"]["peak_rss_bytes"] or 0) > 0 for row in (stopped, followup))
        )
        pairs.append({
            "iteration": iteration, "input_acknowledged": acknowledged, "cancel_requested": requested,
            "cancel": records[0], "followup": records[1], "criterion_status": "PASS" if passed else "FAIL",
        })
    return {"request_utf8": payload.decode("utf-8"), "request_sha256": digest, "expected": expected, "pairs": pairs}


def main():
    """Emit a measured receipt; fail if Linux computation or platform denial disagrees."""
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_worker_examples.py")
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    linux_x64 = sys.platform == "linux" and platform.machine().lower() == "x86_64"
    report = {
        "schema_version": 1, "scope": "fixed trusted developer worker examples and control probes",
        "runtime": runtime, "system": platform.system(), "checkout_revision": git(["rev-parse", "HEAD"])["value"],
        "runner_sources_sha256": {
            name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ("run_worker_examples.py", "worker_cancellation.py", "run_arithmetic_examples.py")
        },
        "profiles": [], "examples": [], "probes": [],
    }
    for capability, a, b, expected in EXAMPLES:
        payload = example_payload(capability, a, b, wall_time_ms=5000)
        digest = hashlib.sha256(payload).hexdigest()
        row = run_trusted(payload)
        usage = row["usage"]
        if linux_x64:
            example_passed = (
                row["status"] == "SUCCESS" and row["code"] is None
                and row["worker_request_sha256"] == digest
                and row["output"] == expected and row["checks"]["mathematical"] == "PASS"
                and usage["exit_code"] == 0 and usage["peak_rss_bytes"] > 0
                and usage["wall_ns"] > 0 and bool(row["identity"]) and bool(row["controls"])
            )
            check = "HAND_DERIVED_EXACT_VALUE"
        else:
            example_passed = (
                row["status"] == "UNAVAILABLE" and row["code"] == "UNSUPPORTED_PLATFORM"
                and row["worker_request_sha256"] is None
                and row["output"] is None and usage["worker_pid"] is None
                and set(row["checks"].values()) == {"NOT_RUN"}
            )
            check = "DENY_UNSUPPORTED_PLATFORM"
        passed = example_passed and row["request_sha256"] == digest and row["capability_id"] == capability
        report["examples"].append({
            "capability_id": capability, "request_utf8": payload.decode("utf-8"),
            "request_sha256": digest, "worker_request_sha256": row["worker_request_sha256"],
            "profile_index": profile_index(report["profiles"], row), "limits": row["limits"],
            "expected": expected, "observed": row["output"], "worker_status": row["status"],
            "worker_code": row["code"], "worker_checks": row["checks"], "usage": usage,
            "criterion": check, "criterion_status": "PASS" if passed else "FAIL",
        })
    if linux_x64:
        report["probes"] = probe_examples(report["profiles"])
        report["cancellation_reuse"] = cancellation_reuse(report["profiles"])
    print(json.dumps(report, sort_keys=True))
    cases = report["examples"] + report["probes"] + report.get("cancellation_reuse", {}).get("pairs", [])
    if any(case["criterion_status"] == "FAIL" for case in cases):
        raise SystemExit("Worker result, request binding or platform behavior disagreed")


if __name__ == "__main__":
    main()
