"""Replay an ASC research reuse report on its source checkout without starting workers."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.contracts import MAX_REQUEST_BYTES, unique_object
from asc.local import make_request, verify_result
from asc.local_kernel import SIGNATURES, decode_local
from asc.resources import _plan_validated


REPORT_LIMIT = 8 * 1024 * 1024
DIMENSIONS = ("mathematical", "numerical", "physical", "empirical")
HOLDS = {"windows_admission": "HOLD", "production_enabled": False, "untrusted_execution": False}
REPORT_SOURCES = ("tools/run_research_reuse.py", "tools/research_reuse_cases.py", "tools/verify_research_reuse.py",
                  "asc/local.py", "asc/local_kernel.py", "asc/dev_worker.py", "asc/dev_worker_child.py",
                  "state/local_capabilities.json")
WORKER_SOURCES = (".python-version", "asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py",
                  "asc/dev_matrix.py", "asc/dev_matrix_check.py", "asc/dev_polynomial.py", "asc/dev_definite_integral.py",
                  "asc/dev_worker.py",
                  "asc/dev_worker_child.py", "asc/evidence.py", "asc/local_kernel.py", "asc/registry.py",
                  "asc/resources.py", "state/local_capabilities.json", "state/resource_policy.json")


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _equal(value, expected, message):
    _need(_canonical(value) == _canonical(expected), message)


def _shape(value, fields, message):
    _need(type(value) is dict and set(value) == set(fields.split()), message)


def _integer(value, low, high=(1 << 63) - 1):
    return type(value) is int and low <= value <= high


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _digest(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _timing(value, fields):
    _shape(value, fields, "timing fields differ from the measured phases")
    _need(all(_integer(v, 0) for v in value.values()), "timing must use nonnegative integer nanoseconds")


def _source_hashes(names):
    # Only caller-fixed project paths are read. Portable source bindings use Git LF.
    return {name: _sha((ROOT / name).read_bytes().replace(b"\r\n", b"\n")) for name in names}


def _worker_fields(receipt, request, elapsed, kernel, sources):
    _shape(receipt, "schema_version scope kind probe request_id request_sha256 worker_request_sha256 capability_id "
           "capability_revision limits usage controls identity output observations checks status code interface_profile",
           "SDK receipt fields")
    _need(receipt["schema_version"] == "ASC-DEV-WORKER-1" and receipt["scope"] == "TRUSTED_DEVELOPMENT"
          and receipt["kind"] == "LOCAL_MATH" and receipt["interface_profile"] == "supervised"
          and receipt["probe"] is None and receipt["observations"] == {}, "receipt scope, profile or observations")
    _worker_measurements(receipt, request, elapsed, kernel, sources)


def _worker_measurements(receipt, request, elapsed, kernel, sources):
    """Check common native controls, toolchain identity, resource usage and process exit."""
    limits = _plan_validated(request)["effective_limits"]
    _equal(receipt["limits"], limits, "effective resource ceilings")
    controls = {"memory_bytes": limits["memory_bytes"], "parent_death_signal": "SIGKILL", "no_new_privs": True,
                "seccomp": "x86_64-allowlist-v1", "process_creation": "DENIED", "filesystem": "DENIED",
                "network": "DENIED", "environment_keys": []}
    _equal(receipt["controls"], controls, "worker control observations")
    identity = receipt["identity"]
    _shape(identity, "python_version python_build python_sha256 kernel_release launcher_sha256 dependencies "
           "stdlib libpython sources", "worker identity fields")
    _need(identity["python_version"] == "3.14.10" and identity["kernel_release"] == kernel
          and type(identity["python_build"]) is str and identity["python_build"].startswith("3.14.10")
          and _digest(identity["python_sha256"]) and _digest(identity["launcher_sha256"])
          and identity["dependencies"] == ["Python standard library"], "worker runtime identity")
    _equal(identity["sources"], sources, "worker source hashes differ from the reviewed source checkout")
    _shape(identity["stdlib"], "math fractions", "standard library identities")
    _need(all(_digest(v) or v == "BUILT_IN" for v in identity["stdlib"].values()), "standard library digest")
    _need(type(identity["libpython"]) is dict and all(type(k) is str and k.startswith("libpython") and "/" not in k
          and _digest(v) for k, v in identity["libpython"].items()), "shared runtime identity")
    usage = receipt["usage"]
    _shape(usage, "worker_pid exit_code wall_ns peak_rss_bytes stdout_bytes stderr_bytes user_cpu_s system_cpu_s",
           "worker measurement fields")
    _need(_integer(usage["worker_pid"], 1) and _integer(usage["exit_code"], 0, 0)
          and _integer(usage["wall_ns"], 1, elapsed) and _integer(usage["peak_rss_bytes"], 1)
          and _integer(usage["stdout_bytes"], 1, limits["result_bytes"]) and _integer(usage["stderr_bytes"], 0, 0),
          "worker PID, exit, wall time, RSS or stream measurements")
    _need(all(type(usage[k]) in (float, int) and math.isfinite(usage[k]) and usage[k] >= 0
              for k in ("user_cpu_s", "system_cpu_s")), "invalid worker CPU measurement")


def _replay_sample(sample, cases, kernel, sources, used_receipts):
    _shape(sample, "workflow repeat steps output reference_output expected workflow_verified baseline_verified timing_ns",
           "sample fields")
    name, steps = sample["workflow"], sample["steps"]
    _need(type(steps) is list and 1 <= len(steps) <= 64, "missing or excessive workflow steps")
    _timing(sample["timing_ns"], "workflow reference independent_verify")
    position = 0
    measured = 0
    rejected = False
    def call(capability, arguments, revision="1"):
        nonlocal position, measured, rejected
        _need(position < len(steps) and not rejected, "workflow step missing or follows terminal rejection")
        step = steps[position]
        position += 1
        _shape(step, "capability request request_sha256 receipt receipt_sha256 audit timing_ns", "step fields")
        _timing(step["timing_ns"], "build execute verify")
        measured += sum(step["timing_ns"].values())
        _need(step["capability"] == capability and type(step["request"]) is str and step["request"].isascii()
              and 0 < len(step["request"]) <= MAX_REQUEST_BYTES, "step capability or exact ASCII request")
        wire = step["request"].encode("ascii")
        req = decode_local(wire)
        _need(req["capability_id"] == capability and step["request_sha256"] == _sha(wire), "step request digest or capability")
        _equal(req["arguments"], arguments, "request arguments do not follow the preceding verified workflow outputs")
        request_id = f'reuse-{name.replace("_", "-")}-{position}'
        _need(wire == make_request(capability, arguments, capability_revision=revision,
                                   request_id=request_id, policy="standard"),
              "noncanonical request bytes, policy or workflow step identifier")
        receipt = step["receipt"]
        digest = _sha(_canonical(receipt))
        _need(step["receipt_sha256"] == digest, "canonical SDK receipt digest")
        _need(digest not in used_receipts, "same measured SDK receipt counted as a second execution")
        used_receipts.add(digest)
        audit = verify_result(wire, receipt)
        _equal(step["audit"], audit, "saved SDK audit disagrees with independent verification")
        _need(audit["byte_binding"] == "MATCH" and audit["execution_authenticity"] == "UNKNOWN",
              "SDK byte binding or execution authenticity")
        _worker_fields(receipt, req, step["timing_ns"]["execute"], kernel, sources)
        terminal = name in cases.REJECTIONS and position == len(steps)
        if terminal:
            _need(receipt["status"] == "ERROR" and receipt["code"] == cases.REJECTIONS[name]
                  and receipt["output"] is None and audit["mathematical"] == "NOT_RUN",
                  "negative control lacks its specific bound error")
            _equal(receipt["checks"], dict.fromkeys(DIMENSIONS, "NOT_RUN"), "negative control check statuses")
            rejected = True
        else:
            _need(receipt["status"] == "SUCCESS" and receipt["code"] is None and audit["mathematical"] == "PASS",
                  "step did not produce a verified exact result")
            checks = dict.fromkeys(DIMENSIONS, "NOT_APPLICABLE")
            checks["mathematical"] = "PASS"
            _equal(receipt["checks"], checks, "reported scientific checks")
        return receipt["output"]

    result = cases.run_workflow(name, call)
    _need(position == len(steps) and rejected == (name in cases.REJECTIONS), "extra steps or missing negative control")
    _need(sample["timing_ns"]["workflow"] >= measured, "workflow timer shorter than its measured sequential calls")
    expected = cases.expected(name)
    reference = cases.reference(name)
    _equal(sample["expected"], expected, "reviewed literal expected result")
    _equal(sample["reference_output"], reference, "independent standard-library baseline")
    _equal(sample["output"], result, "terminal workflow result")
    _equal(result, expected, "workflow result differs from its expected answer")
    _equal(reference, expected, "reference result differs from its expected answer")
    _need(cases.verify_workflow(name, result) is True and cases.verify_workflow(name, reference) is True
          and sample["workflow_verified"] is True and sample["baseline_verified"] is True,
          "independent workflow verification or baseline claim")


def verify_report(report, *, expected_revision=None):
    """Recompute the case suite, request bindings and timing consistency from local bytes."""
    result = {"status": "INVALID", "errors": [], "execution_authenticity": "UNKNOWN"}
    errors = result["errors"]
    try:
        from tools import research_reuse_cases as cases
        _shape(report, "schema revision source_sha256 runtime platform profile catalog setup_ns repeats samples "
               "status scientific_checks holds", "report fields")
        if report["schema"] == "ASC-RESEARCH-REUSE-1":
            raise ValueError("Use the archived R31 verifier and its bound source checkout; see docs/RESEARCH_REUSE_BENCHMARK.md")
        _need(report["schema"] == "ASC-RESEARCH-REUSE-2" and report["profile"] == "supervised", "report schema or profile")
        revision = report["revision"]
        _need(type(revision) is str and re.fullmatch("[0-9a-f]{40}", revision) is not None
              and (expected_revision is None or revision == expected_revision), "producer revision mismatch")
        _equal(report["source_sha256"], _source_hashes(REPORT_SOURCES), "producer source hashes differ from checkout")
        _equal(report["holds"], HOLDS, "acceptance or execution scope changed")
        _equal(report["runtime"], {"implementation": "CPython", "version": "3.14.10", "free_threaded": False},
               "measurement runtime scope")
        _shape(report["platform"], "system machine kernel", "measurement platform fields")
        platform = report["platform"]
        _need(platform["system"] == "Linux" and platform["machine"] == "x86_64" and type(platform["kernel"]) is str
              and 0 < len(platform["kernel"]) <= 256, "measurement platform scope")
        catalog = {capability: ["1"] for capability in SIGNATURES}
        catalog["math.matrix.solve_general"] = ["1", "2"]
        _equal(report["catalog"], catalog, "disclosed SDK catalog and revisions")
        _timing(report["setup_ns"], "sdk_import catalog_discovery")
        repeats, samples = report["repeats"], report["samples"]
        _need(_integer(repeats, 1, 5) and type(samples) is list and len(samples) == len(cases.WORKFLOWS) * repeats,
              "workflow repetition count or coverage")
        required = {(name, repeat) for name in cases.WORKFLOWS for repeat in range(1, repeats + 1)}
        sources = _source_hashes(WORKER_SOURCES)
        used_receipts = set()
        for index, sample in enumerate(samples, 1):
            try:
                _need(type(sample) is dict and type(sample.get("workflow")) is str
                      and _integer(sample.get("repeat"), 1, repeats), "workflow or repeat identifier")
                key = sample["workflow"], sample["repeat"]
                _need(key in required, "duplicate or unrecognized workflow repetition")
                required.remove(key)
                _replay_sample(sample, cases, platform["kernel"], sources, used_receipts)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, IndexError) as exc:
                errors.append(f"sample {index}: {exc}")
        if required:
            errors.append("required workflow repetitions missing")
        checks = dict.fromkeys(DIMENSIONS, "NOT_APPLICABLE")
        checks.update(mathematical="FAIL" if errors else "PASS", execution_authenticity="UNKNOWN")
        _equal(report["scientific_checks"], checks, "overall scientific checks contradict replay")
        _need(report["status"] == ("FAIL" if errors else "PASS"), "overall report status contradicts replay")
    except (ValueError, TypeError, KeyError, AttributeError, OSError, OverflowError, RecursionError, IndexError) as exc:
        errors.append(str(exc))
    if not errors:
        result["status"] = "VERIFIED"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path, help="one complete JSON report from the measured producer")
    parser.add_argument("--revision", help="expected full producer commit SHA")
    args = parser.parse_args(argv)
    try:
        with args.report.open("rb") as stream:
            data = stream.read(REPORT_LIMIT + 1)
        _need(0 < len(data) <= REPORT_LIMIT, "empty or oversized report")
        def reject_constant(_):
            raise ValueError("nonfinite JSON number")
        report = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
        result = verify_report(report, expected_revision=args.revision)
    except (OSError, ValueError, RecursionError) as exc:
        result = {"status": "INVALID", "errors": [str(exc)], "execution_authenticity": "UNKNOWN"}
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":"), sort_keys=True))
    return int(result["status"] != "VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
