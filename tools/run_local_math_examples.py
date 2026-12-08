"""Reproduce the complete local capability catalog using exact hand-derived examples."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.local import discover, execute, make_request, make_reviewed_request, verify_result
from check_runtime import observed_runtime, verify_runtime
from resume import git
from run_arithmetic_examples import EXAMPLES
from run_exact_kernel_examples import versioned_kernel_examples
from validate_state import load


def examples():
    """Hand-derived scalar and aggregate examples for every SDK capability."""
    for capability, a, b, expected in EXAMPLES:
        yield capability, "1", {"a": a, "b": b}, expected
    yield from versioned_kernel_examples()


def main():
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    catalog = discover()
    native = catalog["host_availability"] == "REQUIRES_PER_RUN_CONTROLS"
    rows = []
    for capability, revision, args, expected in examples():
        payload = make_request(capability, args, request_id="example-" + capability.split(".")[-1],
                               capability_revision=revision)
        receipt = execute(payload)
        audit = verify_result(payload, receipt)
        if native:
            passed = receipt["status"] == "SUCCESS" and receipt["output"] == expected and audit["mathematical"] == "PASS"
        else:
            passed = (receipt["status"] == "UNAVAILABLE" and receipt["code"] == "UNSUPPORTED_PLATFORM"
                      and receipt["usage"]["worker_pid"] is None and audit["mathematical"] == "NOT_RUN")
        rows.append({"id": capability, "revision": revision, "expected": expected, "output": receipt["output"],
                     "request_sha256": receipt["request_sha256"], "worker_sha256": receipt["worker_request_sha256"],
                     "status": receipt["status"], "code": receipt["code"], "checks": receipt["checks"],
                     "wall_ns": receipt["usage"]["wall_ns"], "peak_rss_bytes": receipt["usage"]["peak_rss_bytes"],
                     "passed": passed})
    advertised = sorted((c["id"], revision) for c in catalog["capabilities"] for revision in c["supported_revisions"])
    exercised = sorted((row["id"], row["revision"]) for row in rows)
    passed = all(row["passed"] for row in rows) and exercised == advertised
    fixture = make_reviewed_request("add") + b"\n"
    reviewed = execute(fixture, profile="reviewed-scalar")
    audit = verify_result(fixture, reviewed, profile="reviewed-scalar")
    passed = passed and audit["mathematical"] == "PASS" and reviewed["output"] == EXAMPLES[0][3]
    print(json.dumps({"checkout_revision": git(["rev-parse","HEAD"])["value"], "runtime": runtime,
                      "criterion": "LOCAL_MATH" if native else "PLATFORM_REFUSAL", "passed": passed,
                      "cases": rows, "reviewed_scalar": {"output": reviewed["output"], "audit": audit,
                      "network": reviewed.get("network", reviewed.get("controls", {}).get("network"))}}, sort_keys=True, separators=(",", ":")))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
