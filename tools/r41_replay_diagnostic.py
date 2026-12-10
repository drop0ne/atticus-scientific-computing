"""Compare frozen R40 captures with both original verifier implementations on this host."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import replay_r41a03 as driver
from tools.r41_diag_environment import capture_environment
from tools.r41_dkw_trace import trace

SUBMITTED = "febce963e18480b1c6d60d65ee38b37cb7997ae6"
SUBMITTED_TREE = "406516b45169ce9f96a5ab6474012b48a539e141"
PACKET = "ASC-WP-20261209-R41-A04-B03"
DIAGNOSTIC_SOURCES = (
    "tools/r41_replay_diagnostic.py", "tools/r41_diag_environment.py", "tools/r41_dkw_trace.py",
    "tools/replay_r41a03.py",
)


def pinned_driver(active):
    path = active / "tools/replay_r41a03.py"
    spec = importlib.util.spec_from_file_location("submitted_replay_driver", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def float_record(value):
    return {"type": "float", "decimal": repr(value), "hex": value.hex(),
            "bits": struct.pack(">d", value).hex()}


def differences(actual, expected, path="study"):
    """Emit every differing field. Keep exact float bits even for signed zero."""
    if isinstance(actual, dict) and isinstance(expected, dict):
        for key in sorted(actual.keys() | expected.keys()):
            field = path + "." + key
            if key not in expected or key not in actual:
                yield {"path": field, "difference": "key presence",
                       "key_in_actual": key in actual, "key_in_reference": key in expected}
            else:
                yield from differences(actual[key], expected[key], field)
    elif isinstance(actual, list) and isinstance(expected, list):
        if len(actual) != len(expected):
            yield {"path": path, "difference": "list length", "actual": len(actual), "expected": len(expected)}
        for i, (a, b) in enumerate(zip(actual, expected)):
            yield from differences(a, b, f"{path}[{i}]")
    elif type(actual) is float and type(expected) is float:
        if actual.hex() != expected.hex():
            yield {"path": path, "difference": "binary64 representation",
                   "actual": float_record(actual), "expected": float_record(expected)}
    elif type(actual) is not type(expected) or actual != expected:
        yield {"path": path, "difference": "type or value", "actual_type": type(actual).__name__,
               "expected_type": type(expected).__name__, "actual": actual, "expected": expected}


def shard_identities(archive, operations):
    result = {}
    for operation in operations:
        shard = driver.load(archive, driver.CAPTURES + "/" + operation + ".json")["result"]
        result[operation] = {key: shard[key] for key in (
            "case", "shard_index", "row_offset", "initial", "checkpoint", "final", "restored_final",
            "restart_verified", "restart_suffix_sha256", "restored_suffix_sha256")}
        result[operation]["chunks"] = [
            {"first_draw": chunk["first_draw"], "registered_chunk_sha256": chunk["sha256"],
             "sample_payload_sha256": driver.digest(driver.canonical(chunk["samples"])),
             "uniform_payload_sha256": driver.digest(driver.canonical(chunk["source_uniforms"]))}
            for chunk in shard["chunks"]]
    return result


def cell(record, implementation, selected, archive, frozen, spec, original):
    historical = implementation == "historical"
    # The submitted worker controls imports and binds each imported project file to its Git blob.
    command = [sys.executable, "-I", "-B", "-S", original.__file__, "_worker", str(selected), str(archive)]
    p = subprocess.run(command, cwd=selected, capture_output=True)
    record.update(worker_exit=p.returncode, stderr=p.stderr.decode("utf-8", errors="backslashreplace"),
                  worker_stdout_sha256=driver.digest(p.stdout), isolation_flags=["-I", "-B", "-S"])
    p.check_returncode()
    receipt = json.loads(p.stdout)
    record["primary"] = receipt
    expected_rev = original.PRODUCER if historical else SUBMITTED
    expected_tree = original.PRODUCER_TREE if historical else SUBMITTED_TREE
    original.require((receipt["revision"], receipt["tree"]) == (expected_rev, expected_tree), "Source checkout")
    primary_hash = receipt["imported_modules"][original.PRIMARY]["sha256"]
    original.require((primary_hash == original.HISTORICAL_PRIMARY) == historical, "Primary selection")
    original.require(("asc/elliptical.py" in receipt["imported_modules"]) == historical, "Factor dependency")
    original.require(receipt["fixtures"][original.FIXTURE] == driver.source(archive, original.FIXTURE),
                     "Fixture differs from accepted R40 blob")

    study = receipt["study"].copy()
    if not historical:
        original.require(study.pop("verifier") == original.ACTIVE_VERSION, "Active verifier version")
    checks = [row for rows in study["checks"].values() for row in rows]
    original.require((study["comparisons"], len(checks), study["shards"], study["sample_rows"]) ==
                     (64, 64, 32, 6144), "Incomplete statistical comparisons")
    record["statistical_passes"] = sum(row["pass"] is True for row in checks)
    tolerance = 0.0 if historical else spec["tolerances"]["reported_summary"]
    predicate = {"method": "submitted replay_r41a03.same_result", "rel_tol": tolerance, "abs_tol": tolerance}
    record["registered_comparison"] = predicate
    observed = study["checks"]["g3"][0]
    actual = observed["observed"]
    expected = frozen["checks"]["g3"][0]["observed"]
    try:
        original.same_result(actual, expected, tolerance, "study.checks.g3[0].observed")
    except ValueError:
        field_disposition = "FAIL"
    else:
        field_disposition = "PASS"
    record["target_field"] = {"path": "study.checks.g3[0].observed", "disposition": field_disposition,
                              "actual": driver.operand(actual), "expected": driver.operand(expected),
                              "abs_tol": tolerance, "rel_tol": tolerance,
                              **driver.mismatch_measurements(actual, expected)}
    try:
        original.same_result(study, frozen, tolerance)
    except ValueError as exc:
        predicate.update(disposition="FAIL", first_mismatch=str(exc))
    else:
        predicate["disposition"] = "PASS"
    record["exact_field_differences_from_frozen"] = list(differences(study, frozen))
    record["downstream_canonical_bytes_equal_frozen"] = original.canonical(study["downstream"]) == original.canonical(frozen["downstream"])
    record["study_sha256"] = original.digest(original.canonical(receipt["study"]))
    traced = trace(archive, selected, historical)
    record["dkw_trace"] = traced
    original.require(observed["test"] == "dkw_0" and traced["observed"]["hex"] == observed["observed"].hex(),
                     "Trace disagrees with selected verifier output")
    record["collection_status"] = "COMPLETE"


def collect(receipt, revision):
    driver.require(re.fullmatch("[0-9a-f]{40}", revision) and driver.oid(ROOT, "HEAD") == revision,
                   "Expected exact diagnostic checkout")
    driver.git(ROOT, "merge-base", "--is-ancestor", SUBMITTED, revision)
    receipt.update(diagnostic_tree=driver.oid(ROOT, "HEAD^{tree}"),
                   diagnostic_sources={name: driver.source(ROOT, name) for name in DIAGNOSTIC_SOURCES})
    receipt["environment"] = capture_environment()
    with tempfile.TemporaryDirectory(prefix="asc-r41-diagnostic-") as directory:
        temp = Path(directory)
        producer = driver.checkout(temp, "producer", driver.PRODUCER)
        archive = driver.checkout(temp, "accepted", driver.ACCEPTED)
        active = driver.checkout(temp, "submitted", SUBMITTED)
        original = pinned_driver(active)
        original.require(driver.oid(archive, "HEAD^{tree}") == original.ACCEPTED_TREE, "Accepted R40 tree")
        frozen_data, spec, inputs = original.historical_inputs(producer, archive)
        frozen = frozen_data["elliptical"]
        receipt.update(inputs=inputs, frozen=frozen, submitted_driver=original.source(active, "tools/replay_r41a03.py"),
                       capture_states=shard_identities(archive, original.operations(spec)))
        for label, root in (("historical", producer), ("active", active)):
            record = receipt["cells"][label] = {"collection_status": "INCOMPLETE"}
            try:
                cell(record, label, root, archive, frozen, spec, original)
            except Exception:
                record["error"] = traceback.format_exc()
        if all(row["collection_status"] == "COMPLETE" for row in receipt["cells"].values()):
            old = receipt["cells"]["historical"]["primary"]["study"]
            new = dict(receipt["cells"]["active"]["primary"]["study"])
            new.pop("verifier")
            receipt["active_minus_historical"] = list(differences(new, old))
            receipt["collection_status"] = "COMPLETE"


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    receipt = {"schema": "ASC-R41-B03-DIAGNOSTIC-MATRIX-1", "packet": PACKET,
               "diagnostic_revision": args.revision, "execution_class": "NON_QUALIFYING_DIAGNOSTIC",
               "native_producer_executions": 0, "collection_status": "INCOMPLETE", "cells": {}}
    with args.output.open("x", encoding="ascii") as out:
        try:
            collect(receipt, args.revision)
        except Exception:
            receipt["error"] = traceback.format_exc()
        json.dump(receipt, out, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":"))
        out.write("\n")
    print(receipt["execution_class"], receipt["collection_status"], driver.digest(args.output.read_bytes()))
    return int(receipt["collection_status"] != "COMPLETE")


if __name__ == "__main__":
    sys.exit(main())
