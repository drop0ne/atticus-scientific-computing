"""Replay the accepted R40 elliptical envelopes with separate historical and candidate verifiers."""
import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PRODUCER = "19aee8d3bac46e9794591beb63f9e2b8880243f3"
PRODUCER_TREE = "10b380be8f2662e215b40ee43b2af61ed0c002dd"
ACCEPTED = "883ea16517d04dc79c773da7b60c37c437d326c6"
ACCEPTED_TREE = "ce160d5b4a9920f27a965ecd62807c97d46bdead"
PREDECESSOR = "61e21eb6b22446c59b4dd493ded0b7c845ab3d6f"
REGISTRATION = "24f0121596daad2806575482708cf17ca037e68a"
PRIMARY = "tools/verify_elliptical_conditioning.py"
HISTORICAL_PRIMARY = "3ec7ca9a9ffb3ef7bfd2be59baee917f14c563456edf82b9bc7e1248abe911f3"
ACTIVE_VERSION = "ASC-ELLIPTICAL-REPLAY-R41A03-1"
ACTIVE_IMPORTS = {
    "asc", "asc.contracts", "asc.numerical_arrays", "asc.registered_results", "asc.statistical_arrays",
    "tools", "tools.verify_elliptical_conditioning", "tools.elliptical_synthetic_bridge",
    "tools.synthetic_measurement_trial", "tools.numerical_cycle", "trials",
    "trials.layered_elliptical_operations", "trials.interface_operations", "trials.r38_operations",
    "trials.spatial_operations", "trials.unequal_copula_operations",
}
CAPTURES = "evidence/reusable_components_001"
REPORTS = "evidence/r40_verification"
FIXTURE = "trials/elliptical_conditioning_v1.json"
SUPPLEMENTS = {
    "elliptical_independent": "elliptical_crosscheck.py",
    "elliptical_mutations": "elliptical_actual_mutations.py",
    "elliptical_bridge": "elliptical_bridge_crosscheck.py",
    "conditional_density": "density_crosscheck.py",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, allow_nan=False).encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(directory, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(directory), *args])


def oid(root, rev):
    return git(root, "rev-parse", "--verify", rev).decode().strip()


def source(root, path):
    data = (root / path).read_bytes()
    # Bind the bytes being used to the revision's raw Git blob, independent of filters.
    git_blob = oid(root, "HEAD:" + path)
    require(data == git(root, "cat-file", "blob", git_blob), "Unbound checkout file: " + path)
    return {"bytes": len(data), "sha256": digest(data), "git_blob": git_blob}


def infrastructure(name):
    """Load reference infrastructure without adding candidate modules to the verifier search path."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checkout(temp, name, revision):
    root = temp / name
    git(ROOT, "clone", "--quiet", "--shared", "--no-checkout", "--no-tags", "--template=",
        "--", str(ROOT), str(root))
    git(root, "-c", "core.hooksPath=/dev/null", "checkout", "--quiet", "--detach", revision)
    require(oid(root, "HEAD") == revision, "Unable to select exact " + name + " revision")
    return root


def load(root, path):
    return json.loads((root / path).read_bytes())


def operations(spec):
    return sorted(spec["operations"], key=lambda op: (spec["operations"][op]["case_index"],
                                                       spec["operations"][op]["shard_index"]))


def historical_inputs(producer, archive):
    manifest = load(archive, CAPTURES + "/manifest.json")
    audit = load(archive, REPORTS + "/producer_sources.json")
    local = load(archive, REPORTS + "/local.json")
    spec = load(producer, FIXTURE)
    ops = operations(spec)
    require(len(ops) == 32 and len(set(ops)) == 32, "Expected all 32 registered shards")
    require(all((r["revision"], r["tree"]) == (PRODUCER, PRODUCER_TREE)
                for r in (manifest, audit, local)), "Historical source identity mismatch")
    require(local["scope"] == "ORIGINAL_LOCAL_PRODUCER" and local["status"] == "PASS_LOCAL"
            and not manifest["ordinary_dispatch"] and manifest["execution_authenticity_on_replay"] == "UNKNOWN",
            "Historical execution class mismatch")
    paths = sorted(set().union(*(audit["paths_by_operation"][op] for op in ops)))
    original_sources = {p: source(producer, p) for p in paths}
    inventory = {}
    for op in ops:
        filename = op + ".json"
        identity = source(archive, CAPTURES + "/" + filename)
        require(manifest["captures"][filename] == {k: identity[k] for k in ("bytes", "sha256")},
                "Original capture bytes mismatch: " + op)
        env = load(archive, CAPTURES + "/" + filename)
        expected = {p: original_sources[p]["sha256"] for p in audit["paths_by_operation"][op]}
        require(expected == {p: audit["sha256"][p] for p in expected}, "Producer source audit: " + op)
        require(env["source"] == dict(revision=PRODUCER, tree=PRODUCER_TREE, clean=True, sha256=expected)
                and env["schema"] == "ASC-NATIVE-TRIAL-6" and env["operation"] == op
                and env["status"] == "PASS" and env["admission"] == "HOLD"
                and env["execution_authenticity"] == "UNKNOWN"
                and env["result"]["operation"] == op
                and digest(canonical(env["result"])) == env["result_sha256"], "Original envelope: " + op)
        inventory[op] = dict(identity, result_sha256=env["result_sha256"])
    compact = {op: {k: row[k] for k in ("bytes", "sha256")} for op, row in inventory.items()}
    binding = digest(canonical(compact))
    require(binding == "89f5c396f3bc02d18e4ffc0279ec3f86e55b1934e6d957e7fea9b3718776a957",
            "Incomplete or altered R40 envelope collection")
    require(digest(canonical(local["elliptical"])) ==
            "f13f4bd2b9b832d4e316bf693c47bf93b5a3b6e2c4ff07259e6c8b3e7f91cacb",
            "Unbound original R40 primary study")
    anchors = {p: source(archive, p) for p in (CAPTURES + "/manifest.json",
                                                REPORTS + "/producer_sources.json", REPORTS + "/local.json")}
    return local, spec, {"archive_revision": ACCEPTED, "archive_tree": ACCEPTED_TREE,
                          "producer_revision": PRODUCER, "producer_tree": PRODUCER_TREE,
                          "anchors": anchors, "original_sources": original_sources,
                          "inventory": inventory, "inventory_sha256": binding}


def require_same_study(computed, frozen):
    """After the original comparisons, require identical typed JSON and float representations.

    Finite binary64 encodings use Python's unique round-tripping decimal spelling. It
    distinguishes the signs of zero and the encodings of adjacent representable values.
    """
    measured = canonical(computed)
    expected = canonical(frozen)
    if measured != expected:
        raise ValueError("Reference runtime failed historical bit-exact study comparison")
    return {"full_study_sha256": digest(measured), "statistical_records": computed["comparisons"],
            "statistical_checks_sha256": digest(canonical(computed["checks"])),
            "downstream_sha256": digest(canonical(computed["downstream"]))}


def result_inventory(stored):
    """Fingerprint the complete per-shard result actually consumed by one verifier.

    The result covers every vector, original uniform, Philox stream/checkpoint,
    restored suffix, law parameters and synthetic study identifier in that shard.
    """
    return {name: digest(canonical(result)) for name, result in sorted(stored.items())}


def changed_capture_control(temp, producer, operation):
    """Submit a modified sample in a disposable clone to the live input gate."""
    negative = checkout(temp, "corrupt-control", ACCEPTED)
    relative = CAPTURES + "/" + operation + ".json"
    sample_file = negative / relative
    original = sample_file.read_bytes()
    altered = json.loads(original)
    observed = altered["result"]["chunks"][0]["samples"]["values"][0]
    replacement = math.nextafter(observed, math.inf)
    altered["result"]["chunks"][0]["samples"]["values"][0] = replacement
    # Keep the changed sample visible even to a validator that checks only the
    # self-reported result hash. The immutable Git/manifest binding must refuse it.
    altered["result_sha256"] = digest(canonical(altered["result"]))
    changed = canonical(altered)
    sample_file.write_bytes(changed)
    expected_message = "Unbound checkout file: " + relative
    try:
        historical_inputs(producer, negative)
    except ValueError as exc:
        if str(exc) != expected_message:
            raise
    else:
        raise ValueError("Modified frozen capture was accepted")
    return {"disposition": "REJECTED", "path": relative, "gate": "historical_inputs -> source",
            "reason": expected_message, "original_sha256": digest(original), "changed_sha256": digest(changed),
            "sample_index": [0, 0, 0], "before_hex": observed.hex(), "changed_hex": replacement.hex(),
            "isolated_clone_revision": ACCEPTED}


def worker(root, archive, reference_instance=None):
    # The driver launches a separate -I -B -S interpreter for each immutable checkout.
    # Only this program and the selected source root are added to the standard library.
    runtime = {}
    if reference_instance is not None:
        identity = infrastructure("r41_reference_identity")
        runtime["before"] = identity.verify_runtime(reference_instance)
    is_historical = oid(root, "HEAD") == PRODUCER
    if not is_historical:
        class ActiveImportGuard:
            def find_spec(self, fullname, path, target=None):
                if fullname.partition(".")[0] in {"asc", "tools", "trials"}:
                    require(fullname in ACTIVE_IMPORTS, "Active verifier dependency denied: " + fullname)
                return None
        sys.meta_path.insert(0, ActiveImportGuard())
    sys.path.insert(0, str(root))
    from tools.verify_elliptical_conditioning import verify_study
    spec = load(root, FIXTURE)
    stored = {op: load(archive, CAPTURES + "/" + op + ".json")["result"] for op in operations(spec)}
    if reference_instance is not None:
        inventory = result_inventory(stored)
    study = verify_study(stored)
    modules = {}
    for name, module in tuple(sys.modules.items()):
        if name.partition(".")[0] not in ("asc", "tools", "trials"):
            continue
        path = getattr(module, "__file__", None)
        if path is not None:
            rel = Path(path).resolve().relative_to(root).as_posix()
            modules[rel] = source(root, rel)
    require(PRIMARY in modules, "Missing selected primary verifier")
    data = {path: source(root, path) for path in (FIXTURE, spec["adapter"]["fixture"])}
    receipt = {"revision": oid(root, "HEAD"), "tree": oid(root, "HEAD^{tree}"),
               "project_import_allowlist": None if is_historical else sorted(ACTIVE_IMPORTS),
               "imported_modules": modules, "fixtures": data, "study": study}
    if reference_instance is not None:
        require(inventory == result_inventory(stored), "Verifier modified input results")
        runtime["after"] = identity.verify_runtime(reference_instance)
        require(runtime["before"]["fingerprint_sha256"] == runtime["after"]["fingerprint_sha256"],
                "Reference runtime fingerprint changed")
        receipt.update(reference_runtime=runtime, consumed_results_sha256=inventory)
    print(json.dumps(receipt, allow_nan=False))


def operand(value):
    record = {"type": type(value).__name__, "repr": repr(value)}
    if type(value) is float:
        record.update(exact_decimal=str(Decimal.from_float(value)), binary64_hex=value.hex(),
                      ieee754_bits_be=struct.pack(">d", value).hex())
    return record


def mismatch_measurements(actual, expected):
    result = {"absolute_difference_exact": None, "relative_difference_exact": None,
              "ulp_distance": None, "relative_denominator": "abs(expected)"}
    if not all(type(v) is float and math.isfinite(v) for v in (actual, expected)):
        return result
    difference = abs(Fraction(actual) - Fraction(expected))
    result["absolute_difference_exact"] = str(difference)
    if expected:
        result["relative_difference_exact"] = str(difference / abs(Fraction(expected)))

    def ordered_index(value):
        bits, = struct.unpack(">Q", struct.pack(">d", value))
        magnitude = bits & ((1 << 63) - 1)
        return -magnitude if bits >> 63 else magnitude

    result["ulp_distance"] = abs(ordered_index(actual) - ordered_index(expected))
    return result


def same_result(actual, expected, tolerance, path="study", on_mismatch=None):
    def check(passed, label, predicate):
        if not passed:
            failure = ValueError(label + path)
            if on_mismatch is not None:
                try:
                    on_mismatch({"path": path, "predicate": predicate, "disposition": "FAIL",
                                 "actual": operand(actual), "expected": operand(expected),
                                 "math_isclose_tolerances": {"relative": tolerance, "absolute": tolerance},
                                 **mismatch_measurements(actual, expected)})
                except Exception as error:
                    failure.add_note(f"Historical mismatch diagnostic failed: {type(error).__name__}: {error}")
            raise failure

    if type(expected) is float and type(actual) is float:
        check(math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance),
              "Value: ", "math.isclose")
    elif isinstance(expected, dict):
        check(isinstance(actual, dict) and actual.keys() == expected.keys(),
              "Keys: ", "dictionary type and key set")
        for key in expected:
            same_result(actual[key], expected[key], tolerance, path + "." + key, on_mismatch)
    elif isinstance(expected, list):
        check(isinstance(actual, list) and len(actual) == len(expected),
              "Length: ", "list type and length")
        for i, value in enumerate(expected):
            same_result(actual[i], value, tolerance, path + f"[{i}]", on_mismatch)
    else:
        check(type(expected) is type(actual) and expected == actual, "Value: ", "exact type and value")


def replay(root, archive, registered, spec, historical, mismatch_output=None, reference_instance=None):
    script = str(Path(__file__).resolve())
    if reference_instance is None:
        command = [sys.executable, "-I", "-B", "-S", script, "_worker", str(root), str(archive)]
    else:
        launcher = infrastructure("r41_reference_runtime")
        command = launcher.reference_worker_command(reference_instance, [
            "-I", "-B", "-S", script, "_reference_worker", str(root), str(archive), str(reference_instance)])
    output = subprocess.check_output(command, cwd=root)
    receipt = json.loads(output)
    study = receipt["study"].copy()
    primary = receipt["imported_modules"][PRIMARY]["sha256"]
    if historical:
        require(primary == HISTORICAL_PRIMARY and "asc/elliptical.py" in receipt["imported_modules"],
                "Original R40 primary and its original factor dependency must be selected")
    else:
        require(primary != HISTORICAL_PRIMARY and study.pop("verifier", None) == ACTIVE_VERSION
                and "asc/elliptical.py" not in receipt["imported_modules"],
                "Active verifier identity or runtime independence mismatch")
    require(study["status"] == "PASS" and study["sample_rows"] == 6144 and study["shards"] == 32
            and study["comparisons"] == 64 and sum(map(len, study["checks"].values())) == 64
            and all(row["pass"] for table in study["checks"].values() for row in table),
            "Incomplete fixed-study replay")
    def write_mismatch(comparison):
        diagnostic = {"schema": "ASC-R41-B03-HISTORICAL-MISMATCH-1",
                      "execution_class": "STRICT_HISTORICAL_REPLAY_FAILURE",
                      "comparison": comparison, "stage": "historical_summary",
                      "producer_revision": receipt["revision"], "producer_tree": receipt["tree"],
                      "verifier": receipt["imported_modules"][PRIMARY], "fixture": receipt["fixtures"][FIXTURE],
                      "archive_revision": oid(archive, "HEAD"), "archive_tree": oid(archive, "HEAD^{tree}"),
                      "original_report": source(archive, REPORTS + "/local.json"),
                      "original_capture_manifest": source(archive, CAPTURES + "/manifest.json"),
                      "driver_revision": oid(ROOT, "HEAD"), "driver_tree": oid(ROOT, "HEAD^{tree}"),
                      "driver": source(ROOT, "tools/replay_r41a03.py")}
        with mismatch_output.open("x", encoding="ascii") as stream:
            json.dump(diagnostic, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")

    same_result(study, registered, spec["tolerances"]["reported_summary"] if not historical else 0.0,
                on_mismatch=write_mismatch if historical and mismatch_output is not None else None)
    require(canonical(study["downstream"]) == canonical(registered["downstream"]),
            "Historical downstream items, scores, events or checkpoint changed")
    receipt["study_sha256"] = digest(canonical(receipt["study"]))
    if reference_instance is not None:
        receipt["exact_reference_comparison"] = require_same_study(study, registered)
        receipt["invocation"] = command
    return receipt


def supplements(temp, producer, archive, local, python):
    captures = archive / CAPTURES
    result = {"execution": "RETAINED_RECORDS_ONLY", "records": {}}
    if python:
        inspect = ("import json, sys, sysconfig, numpy, scipy; "
                   "print(json.dumps([sys.implementation.name, list(sys.version_info[:3]), "
                   "bool(sysconfig.get_config_var('Py_GIL_DISABLED')), numpy.__version__, scipy.__version__]))")
        runtime = json.loads(subprocess.check_output([python, "-I", "-B", "-c", inspect], cwd=temp))
        require(runtime == ["cpython", [3, 14, 10], False, "2.5.5", "1.18.1"],
                "Supplemental replay requires original pinned interpreter and numerical package versions")
        result.update(execution="REPLAYED_EXISTING_R40_SUPPLEMENTAL_CHECKS", runtime=runtime)
    for name, filename in SUPPLEMENTS.items():
        record = local["independent_checks"][name]
        script = REPORTS + "/replay/" + filename
        identity = source(archive, record["path"])
        require(identity["sha256"] == record["sha256"] and identity["bytes"] == record["bytes"],
                "Unbound original supplemental report: " + name)
        expected = load(archive, record["path"])
        require(expected["status"] == "PASS", "Original supplemental status: " + name)
        details = {"original_receipt": identity, "script": source(archive, script)}
        if python:
            target = temp / (name + ".json")
            args = [captures] if name == "conditional_density" else [producer, captures]
            subprocess.run([python, "-I", "-B", str(archive / script), *map(str, args), str(target)],
                           cwd=temp, check=True, stdout=subprocess.DEVNULL)
            actual = json.loads(target.read_bytes())
            same_result(actual, expected, 2e-12, name)
            details["replayed"] = {"bytes": target.stat().st_size, "sha256": digest(target.read_bytes()),
                                   "result": actual}
        result["records"][name] = details
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True, help="Full committed A03 candidate Git SHA")
    parser.add_argument("--output", type=Path, required=True, help="New offline replay receipt")
    parser.add_argument("--historical-mismatch-output", type=Path,
                        help="New diagnostic file for the first strict historical summary mismatch")
    parser.add_argument("--supplemental-python", help="Optional pinned R40 numerical interpreter")
    parser.add_argument("--reference-instance", type=Path,
                        help="Explicit reference runtime root for both isolated primary workers")
    args = parser.parse_args()
    require(re.fullmatch("[0-9a-f]{40}", args.revision) and oid(ROOT, "HEAD") == args.revision,
            "An exact checked-out candidate revision is required")
    require(not args.output.exists(), "Replay receipt already exists")
    if args.historical_mismatch_output is not None:
        require(args.historical_mismatch_output.resolve() != args.output.resolve()
                and not args.historical_mismatch_output.exists(), "Expected a separate new diagnostic path")
    runner = source(ROOT, "tools/replay_r41a03.py")
    ancestry = ["bf62c22d21fdd36148cea88b2dc63bbafb5ddf6b",
                "b2546b6f7d6c4040391f3d700d2bc8ee93217c3b", "f1f1b8c87b9c220bf1b857e17f644946c4c8a1e8",
                PRODUCER, ACCEPTED, PREDECESSOR, REGISTRATION, args.revision]
    for parent, child in zip(ancestry, ancestry[1:]):
        git(ROOT, "merge-base", "--is-ancestor", parent, child)
    require(oid(ROOT, PRODUCER + "^{tree}") == PRODUCER_TREE and
            oid(ROOT, ACCEPTED + "^{tree}") == ACCEPTED_TREE, "R40 checkout identity mismatch")
    with tempfile.TemporaryDirectory(prefix="asc-elliptical-") as directory:
        temp = Path(directory)
        producer = checkout(temp, "producer", PRODUCER)
        archive = checkout(temp, "r40", ACCEPTED)
        active = checkout(temp, "active", args.revision)
        local, spec, inputs = historical_inputs(producer, archive)
        instance = args.reference_instance.resolve() if args.reference_instance is not None else None
        old = replay(producer, archive, local["elliptical"], spec, historical=True,
                     mismatch_output=args.historical_mismatch_output, reference_instance=instance)
        new = replay(active, archive, local["elliptical"], spec, historical=False, reference_instance=instance)
        sup = supplements(temp, producer, archive, local, args.supplemental_python)
        receipt = {"schema": "ASC-R41A03-OFFLINE-REPLAY-1", "status": "PASS",
                   "execution_class": "OFFLINE_CAPTURE_REPLAY", "execution_authenticity": "UNKNOWN",
                   "native_producer_executions": 0, "runtime": sys.version, "ancestry": ancestry,
                   "inputs": inputs, "runner": runner, "historical": old, "active": new, "supplemental": sup}
        if instance is not None:
            original = {op: row["result_sha256"] for op, row in inputs["inventory"].items()}
            require(old["consumed_results_sha256"] == original == new["consumed_results_sha256"],
                    "Consumed results differ from original frozen inventory")
            proof = {key: row["exact_reference_comparison"] for key, row in
                     (("historical", old), ("active", new))}
            fingerprint = old["reference_runtime"]["before"]["fingerprint_sha256"]
            require(fingerprint == new["reference_runtime"]["before"]["fingerprint_sha256"],
                    "Primary runtime fingerprints differ")
            control = changed_capture_control(temp, producer, operations(spec)[0])
            receipt["reference_qualification"] = {
                "class": "HISTORICAL_EXACT", "status": "PASS", "fingerprint_sha256": fingerprint,
                "independent_primary_comparisons": proof, "original_shards": len(original),
                "consumed_results_inventory_sha256": digest(canonical(original)),
                "altered_frozen_capture_control": control}
    with args.output.open("x", encoding="ascii") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print("PASS 32 original envelopes, 6144 rows and 64 comparisons per primary", digest(args.output.read_bytes()))


if __name__ == "__main__":
    if sys.argv[1:2] == ["_worker"]:
        worker(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    elif sys.argv[1:2] == ["_reference_worker"]:
        worker(*(Path(path).resolve() for path in sys.argv[2:]))
    else:
        main()
