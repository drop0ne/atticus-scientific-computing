"""Replay a fixed ASC research reuse report and print its measured costs and shared operations."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import unique_object
from tools.verify_research_reuse import REPORT_LIMIT, verify_report


def _median(measurements):
    """Exact arithmetic median. Integer results stay numbers; a half-unit uses decimal text."""
    ordered = sorted(measurements)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    whole, half = divmod(ordered[middle-1] + ordered[middle], 2)
    return f"{whole}.5" if half else whole


def summarize(report, *, expected_revision=None):
    """Verify the complete report, then summarize observations without executing the SDK worker."""
    verification = verify_report(report, expected_revision=expected_revision)
    if verification["status"] != "VERIFIED":
        raise ValueError("report verification failed: " + "; ".join(verification["errors"]))

    groups = {}
    for sample in report["samples"]:
        groups.setdefault(sample["workflow"], []).append(sample)
    workflows, consumers = {}, {}
    used_revisions = set()
    for name, samples in sorted(groups.items()):
        steps = samples[0]["steps"]
        operations = sorted({step["capability"] for step in steps})
        revisions = sorted({(step["capability"], step["receipt"]["capability_revision"]) for step in steps})
        used_revisions.update(revisions)
        for capability in operations:
            consumers.setdefault(capability, []).append(name)
        timing = {key: _median(s["timing_ns"][field] for s in samples) for key, field in
                  (("workflow", "workflow"), ("independent_verify", "independent_verify"), ("baseline", "reference"))}
        timing["workflow_with_independent_verify"] = _median(
            s["timing_ns"]["workflow"] + s["timing_ns"]["independent_verify"] for s in samples)
        for key, field in (("execute", "execute"), ("sdk_verify", "verify"), ("request_build", "build")):
            timing[key] = _median(sum(step["timing_ns"][field] for step in s["steps"]) for s in samples)
        terminal = steps[-1]
        workflows[name] = {
            "calls_per_repeat": len(steps), "total_calls": sum(len(s["steps"]) for s in samples),
            "distinct_operation_count": len(operations), "distinct_operations": operations,
            "operation_revisions": revisions,
            "median_ns": timing,
            "median_peak_worker_rss_bytes": _median(max(step["receipt"]["usage"]["peak_rss_bytes"]
                                                        for step in s["steps"]) for s in samples),
            "outcome": {"status": terminal["receipt"]["status"], "code": terminal["receipt"]["code"],
                        "mathematical": terminal["audit"]["mathematical"], "output": samples[0]["output"]},
        }
    comparisons = {}
    for name in ("affine_system", "inconsistent_system"):
        original = workflows[name]["outcome"]["output"]
        augmented = workflows[name + "_v2"]["outcome"]["output"].copy()
        witness = augmented.pop("inconsistency_witness")
        comparisons[name] = {"revision_1_and_2_common_fields_equal": augmented == original,
                             "revision_2_witness": witness}
    comparisons["degree_32"] = {"primitive_result_code": workflows["polynomial_degree_limit"]["outcome"]["code"],
                                "definite_scalar": workflows["definite_degree_32"]["outcome"]["output"]}
    return {
        "schema": "ASC-RESEARCH-REUSE-SUMMARY-2", "status": verification["status"], "revision": report["revision"],
        "execution_authenticity": verification["execution_authenticity"], "repeats": report["repeats"],
        "platform": report["platform"], "runtime": report["runtime"], "setup_ns": report["setup_ns"],
        "median_definition": "Arithmetic median across repeats. Half nanoseconds or bytes use exact decimal strings. "
                             "Step times are summed and worker peak RSS is maximized within each repeat first. "
                             "Workflow includes request build, execution and SDK verification. Its separate "
                             "independent verification is included only in workflow_with_independent_verify.",
        "total_calls": sum(row["total_calls"] for row in workflows.values()),
        "distinct_operation_count": len(consumers), "distinct_operations": sorted(consumers),
        "distinct_operation_revision_count": len(used_revisions), "operation_revisions": sorted(used_revisions),
        "shared_contract_operations": {cap: names for cap, names in sorted(consumers.items()) if len(names) > 1},
        "comparisons": comparisons, "workflows": workflows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path, help="complete JSON report from the measurement checkout")
    parser.add_argument("--revision", help="expected full producer commit SHA")
    args = parser.parse_args(argv)

    def reject_constant(value):
        raise ValueError("nonfinite JSON constant " + value)

    try:
        with args.report.open("rb") as stream:
            data = stream.read(REPORT_LIMIT + 1)
        if not 0 < len(data) <= REPORT_LIMIT:
            raise ValueError("empty or oversized report")
        report = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
        result = summarize(report, expected_revision=args.revision)
        result["report_sha256"] = hashlib.sha256(data).hexdigest()
    except (OSError, ValueError, RecursionError) as exc:
        result = {"status": "INVALID", "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False))
    return int(result["status"] != "VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
