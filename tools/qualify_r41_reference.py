"""Qualify two fresh reference math runtimes against the frozen R40 replay contract."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[1]
REPORT = "reference-qualification.json"
REPLAYS = ("replay.json", "reference-repeat.json")
STABLE = ("fingerprint_sha256", "independent_primary_comparisons", "original_shards",
          "consumed_results_inventory_sha256")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def original(path):
    raw = path.read_bytes()
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def load(path):
    return json.loads(path.read_bytes())


def stream(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "base64": base64.b64encode(data).decode("ascii")}


def execute(record, command):
    start = time.monotonic_ns()
    result = subprocess.run(command, cwd=ROOT, capture_output=True)
    record.update(argv=command, exit_code=result.returncode, wall_ns=time.monotonic_ns()-start,
                  stdout=stream(result.stdout), stderr=stream(result.stderr))
    require(result.returncode == 0, f"{Path(command[3]).name} exited {result.returncode}")


def check_pair(directory, report):
    """Validate retained receipts without constructing a new runtime or executing either verifier."""
    from tools.replay_r41a03 import ACCEPTED, ACTIVE_VERSION, PRODUCER, canonical, digest, require_same_study

    require(report["schema"] == "ASC-B04-REFERENCE-QUALIFICATION-1", "Unknown qualification receipt")
    frozen = json.loads(subprocess.check_output(
        ["git", "--no-replace-objects", "show", ACCEPTED + ":evidence/r40_verification/local.json"],
        cwd=ROOT))["elliptical"]
    ids = []
    expected = None
    for name, instance in zip(REPLAYS, report["instances"], strict=True):
        require(original(directory/name) == instance["original_replay"], "Changed original " + name)
        replay = load(directory/name)
        q = replay["reference_qualification"]
        require(replay["status"] == q["status"] == "PASS" and q["class"] == "HISTORICAL_EXACT"
                and q["original_shards"] == 32 and replay["native_producer_executions"] == 0,
                "Missing exact replay proof")
        require((replay["active"]["revision"], replay["active"]["tree"]) ==
                (report["revision"], report["tree"]), "Foreign replay source")
        require(q["altered_frozen_capture_control"]["disposition"] == "REJECTED",
                "Altered frozen capture was accepted")
        for worker in ("historical", "active"):
            primary = replay[worker]
            study = dict(primary["study"])
            if worker == "active":
                require(study.pop("verifier") == ACTIVE_VERSION, "Wrong active verifier")
            else:
                require(primary["revision"] == PRODUCER, "Wrong historical verifier")
            require((study["status"], study["sample_rows"], study["comparisons"]) == ("PASS", 6144, 64)
                    and require_same_study(study, frozen) == q["independent_primary_comparisons"][worker],
                    "Incomplete reference study")
            require(digest(canonical(primary["consumed_results_sha256"])) == q["consumed_results_inventory_sha256"]
                    and all(proof["fingerprint_sha256"] == q["fingerprint_sha256"]
                            for proof in (primary["reference_runtime"]["before"], primary["reference_runtime"]["after"])),
                    "Runtime or input binding differs")
        require(instance["accuracy"]["status"] == "PASS"
                and instance["negative_controls"]["status"] == "PASS", "Reference controls incomplete")
        stable = {key: q[key] for key in STABLE}
        if expected is not None:
            require(stable == expected, "Fresh instances disagree")
        expected = stable
        ids.append(instance["instance_id"])
    require(len(set(ids)) == 2 and all(ids), "Two fresh instances are required")
    return expected


def qualify(args):
    # The driver runs on the locked scientific host. Each primary worker runs under the
    # independently verified loader and interpreter built for that instance.
    sys.path.insert(0, str(ROOT))
    from tools.r41_reference_accuracy import probe_accuracy
    from tools.r41_reference_identity import negative_controls

    directory = args.directory.resolve()
    require(directory.is_dir(), "Expected qualification output directory")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    require(revision == args.revision, "Wrong qualification checkout")
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, text=True).strip()
    report = {"schema": "ASC-B04-REFERENCE-QUALIFICATION-1", "status": "FAIL",
              "revision": revision, "tree": tree, "instances": [],
              "platform_equivalence": "DEFERRED", "execution_class": "REFERENCE_RUNTIME_QUALIFICATION"}
    with (directory/REPORT).open("x", encoding="ascii") as output:
        try:
            with tempfile.TemporaryDirectory(prefix="asc-b04-") as scratch:
                work = Path(scratch)
                cache = args.cache.resolve() if args.cache else work/"artifacts"
                for index, filename in enumerate(REPLAYS, 1):
                    root = work/f"instance-{index}"
                    item = {"bootstrap": {}, "replay": {}}
                    report["instances"].append(item)
                    execute(item["bootstrap"], [sys.executable, "-I", "-B", "tools/r41_reference_runtime.py",
                                                "--instance", str(root), "--cache", str(cache)])
                    construction = load(root/"construction.json")
                    item.update(construction=construction, instance_id=construction["instance_id"])
                    item["accuracy"] = probe_accuracy(root)
                    item["negative_controls"] = negative_controls(root)
                    require(item["accuracy"]["status"] == item["negative_controls"]["status"] == "PASS",
                            "Reference runtime qualification control failed")
                    mismatch = "historical-mismatch.json" if index == 1 else "reference-repeat-mismatch.json"
                    execute(item["replay"], [sys.executable, "-I", "-B", "tools/replay_r41a03.py",
                                            "--revision", revision, "--output", str(directory/filename),
                                            "--supplemental-python", sys.executable,
                                            "--historical-mismatch-output", str(directory/mismatch),
                                            "--reference-instance", str(root)])
                    item["original_replay"] = original(directory/filename)
                report["identical_reference_results"] = check_pair(directory, report)
                report["status"] = "PASS"
        except Exception as exc:
            report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        json.dump(report, output, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)
        output.write("\n")
    if report["status"] != "PASS":
        print(report["error"], file=sys.stderr)
    print("Reference runtime qualification", report["status"], original(directory/REPORT)["sha256"])
    return report["status"] == "PASS"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--cache", type=Path, help="Optional cache of immutable, SHA-256-verified downloads")
    sys.exit(0 if qualify(parser.parse_args()) else 1)
