"""Measure fixed synthetic research workflows through the supervised ASC-LOCAL-1 SDK."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SOURCE_PATHS = (
    "tools/run_research_reuse.py", "tools/research_reuse_cases.py", "tools/verify_research_reuse.py",
    "asc/local.py", "asc/local_kernel.py", "asc/dev_worker.py", "asc/dev_worker_child.py",
    "state/local_capabilities.json",
)


def canonical(value):
    """Encode the receipt using stable JSON field ordering and exact integer timestamps."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def source_digests(root=ROOT):
    """Bind the measurement and replay code. Worker receipts also bind their source closure."""
    return {name: hashlib.sha256((root / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in SOURCE_PATHS}


def measure(function, *args, **kwargs):
    start = perf_counter_ns()
    value = function(*args, **kwargs)
    return value, perf_counter_ns() - start


class UnexpectedStep(Exception):
    """Stop a dependent workflow after recording a failed prerequisite."""


def sample(sdk, cases, name, repeat):
    steps = []

    def call(capability, arguments, revision="1"):
        request_id = f"reuse-{name.replace('_', '-')}-{len(steps) + 1}"
        payload, build = measure(sdk.make_request, capability, arguments, capability_revision=revision,
                                 request_id=request_id, policy="standard")
        receipt, execute = measure(sdk.execute, payload, profile="supervised")
        audit, verify = measure(sdk.verify_result, payload, receipt, profile="supervised")
        steps.append({"capability": capability, "request": payload.decode("ascii"),
                      "request_sha256": hashlib.sha256(payload).hexdigest(), "receipt": receipt,
                      "receipt_sha256": hashlib.sha256(canonical(receipt)).hexdigest(), "audit": audit,
                      "timing_ns": {"build": build, "execute": execute, "verify": verify}})
        if receipt["status"] == "SUCCESS" and audit["mathematical"] == "PASS" and audit["byte_binding"] == "MATCH":
            return receipt["output"]
        if (name in cases.REJECTIONS and receipt["status"] == "ERROR" and receipt["code"] == cases.REJECTIONS[name]
                and receipt["output"] is None and audit["byte_binding"] == "MATCH"):
            return None
        raise UnexpectedStep

    # The baseline includes its own construction of typed results and excludes ASC worker startup.
    reference, reference_ns = measure(cases.reference, name)
    expected = cases.expected(name)
    start = perf_counter_ns()
    completed = True
    try:
        output = cases.run_workflow(name, call)
    except UnexpectedStep:
        output, completed = None, False
    workflow_ns = perf_counter_ns() - start
    valid, independent_ns = measure(cases.verify_workflow, name, output)
    return {"workflow": name, "repeat": repeat, "steps": steps, "output": output,
            "reference_output": reference, "expected": expected,
            "workflow_verified": bool(completed and valid and output == expected),
            "baseline_verified": bool(reference == expected and cases.verify_workflow(name, reference)),
            "timing_ns": {"workflow": workflow_ns, "reference": reference_ns, "independent_verify": independent_ns}}


def run(repeats):
    """Measure one fresh SDK import/discovery and 1–5 successive complete workflow suites."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    revision = git("rev-parse", "--verify", "HEAD")
    git("ls-files", "--error-unmatch", "--", *SOURCE_PATHS)
    if git("status", "--porcelain", "--", "asc", "tools", "state/local_capabilities.json",
           "state/resource_policy.json", ".python-version"):
        raise ValueError("A clean measurement-source checkout is required")
    if not 1 <= repeats <= 5:
        raise ValueError("repeats must be between one and five")
    start = perf_counter_ns()
    from asc import local
    import_ns = perf_counter_ns() - start
    catalog, discovery_ns = measure(local.discover)
    if catalog["host_availability"] != "REQUIRES_PER_RUN_CONTROLS":
        raise ValueError("The benchmark requires the accepted pinned Linux developer runtime")
    import research_reuse_cases as cases
    samples = [sample(local, cases, name, i) for i in range(1, repeats + 1) for name in cases.WORKFLOWS]
    passed = all(s["workflow_verified"] and s["baseline_verified"] for s in samples)
    status = "PASS" if passed else "FAIL"
    return {"schema": "ASC-RESEARCH-REUSE-2", "revision": revision, "source_sha256": source_digests(),
            "runtime": {"implementation": platform.python_implementation(), "version": platform.python_version(),
                        "free_threaded": bool(sysconfig.get_config_var("Py_GIL_DISABLED"))},
            "platform": {"system": platform.system(), "machine": platform.machine(), "kernel": platform.release()},
            "profile": "supervised", "catalog": {d["id"]: d["supported_revisions"] for d in catalog["capabilities"]},
            "setup_ns": {"sdk_import": import_ns, "catalog_discovery": discovery_ns}, "repeats": repeats,
            "samples": samples, "status": status, "scientific_checks": {"mathematical": status,
            "numerical": "NOT_APPLICABLE", "physical": "NOT_APPLICABLE", "empirical": "NOT_APPLICABLE",
            "execution_authenticity": "UNKNOWN"}, "holds": {"windows_admission": "HOLD",
            "production_enabled": False, "untrusted_execution": False}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--output", type=Path, required=True, help="new JSON evidence file")
    parser.add_argument("--emit-evidence", action="store_true", help="emit the complete report in bounded CI log lines")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output exists; choose a new evidence path")
    report = run(args.repeats)
    data = canonical(report) + b"\n"
    with args.output.open("xb") as stream:
        stream.write(data)
    digest = hashlib.sha256(data).hexdigest()
    if args.emit_evidence:
        # Structured ASCII JSON can be reconstructed exactly from the numbered pieces.
        for i in range(0, len(data) - 1, 8192):
            print("ASC_REUSE_PART", i // 8192, data[i:i + 8192].rstrip(b"\n").decode("ascii"))
    print(json.dumps({"scope": report["schema"], "revision": report["revision"], "samples": len(report["samples"]),
                      "sha256": digest, "bytes": len(data), "status": report["status"]}, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
