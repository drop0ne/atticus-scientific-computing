"""Collect four fixed Linux qualification receipts and recover their exact bytes from job logs."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
GATES = ("conditioning", "adversarial", "resources", "replay")
STATUS = "status.json"
LIMIT = 2 * 1024 * 1024


def require(check, message):
    if not check:
        raise ValueError(message)


def fingerprint(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def original_output(raw):
    return {**fingerprint(raw), "base64": base64.b64encode(raw).decode("ascii")}


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(ROOT), *args], text=True).strip()


def event_identity(args):
    require(re.fullmatch("[0-9a-f]{40}", args.revision) and args.run_id > 0 and args.attempt > 0,
            "Invalid hosted event identity")
    return {"event": args.event, "run_id": args.run_id, "run_attempt": args.attempt,
            "job": "numerical-foundations", "revision": args.revision, "tree": git("rev-parse", args.revision + "^{tree}")}


def commands(python, revision, directory):
    return {
        "conditioning": [python, "-B", "-m", "tools.run_conditioning_r41a", str(directory / "conditioning.json")],
        "adversarial": [python, "-B", "-m", "tools.qualify_r41a03", str(directory / "adversarial.json")],
        "resources": [python, "-I", "-B", "tools/measure_r41a03_conditioning.py", str(directory / "resources.json")],
        "replay": [python, "-I", "-B", "tools/qualify_r41_reference.py",
                   "--revision", revision, "--directory", str(directory)],
    }


def read_original(path):
    require(0 < path.stat().st_size <= LIMIT, "Out-of-bounds receipt: " + path.name)
    return path.read_bytes()


def check_science(name, receipt, event):
    require(receipt["status"] == "PASS", name + " did not pass")
    source = receipt["active"] if name == "replay" else receipt["source"]
    require(all(source[k] == event[k] for k in ("revision", "tree")), name + " checkout identity")
    if name == "conditioning":
        require((receipt["case_total"], receipt["case_passed"], receipt["api_calls"]) == (45, 45, 90),
                "Incomplete registered conditioning calls")
    elif name == "adversarial":
        counts = receipt["counts"]
        require((counts["mutations"], counts["mathematical_refusals"], counts["invariant_groups_passed"]) == (11, 11, 5)
                and sum(r["passed_probes"] for r in receipt["invariants"].values()) == 149,
                "Incomplete adversarial qualification")
    elif name == "resources":
        registration = json.loads((ROOT / "trials/r41a03_resource_registration.json").read_bytes())
        expected = {(group, mode) for group in registration["groups"] for mode in ("trace", "clean")}
        children = receipt["children"]
        require(len(children) == len(expected) and {(r["group"], r["mode"]) for r in children} == expected
                and all(r["status"] == "PASS" for r in children), "Incomplete Linux resource qualification")
    elif name == "replay":
        proof = receipt["reference_qualification"]
        require(proof["class"] == "HISTORICAL_EXACT" and proof["status"] == "PASS"
                and proof["original_shards"] == 32, "Missing qualified historical exact replay")
        require(receipt["ancestry"][-1] == event["revision"] and receipt["native_producer_executions"] == 0
                and receipt["supplemental"]["execution"] == "REPLAYED_EXISTING_R40_SUPPLEMENTAL_CHECKS"
                and len(receipt["supplemental"]["records"]) == 4, "Incomplete historical replay")
        for key in ("historical", "active"):
            study = receipt[key]["study"]
            require((study["status"], study["shards"], study["sample_rows"], study["comparisons"]) ==
                    ("PASS", 32, 6144, 64), "Incomplete elliptical study: " + key)


def run(args):
    directory = args.directory.resolve()
    directory.mkdir(exist_ok=False)
    event = event_identity(args)
    require(git("rev-parse", "HEAD") == event["revision"], "Hosted checkout differs from event revision")
    details = {"schema": "ASC-R41A04-HOSTED-QUALIFICATION-1", "source": event, "commands": {}, "preparation_outcome": args.preparation, "status": "FAIL"}
    for name, command in commands(str(args.python.absolute()), args.revision, directory).items():
        start = time.monotonic_ns()
        row = details["commands"][name] = {"argv": command, "status": "FAIL", "exit_code": None}
        stdout = stderr = b""
        try:
            require(args.preparation == "success", "Blocked by locked numerical preparation: " + args.preparation)
            proc = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            stdout, stderr = proc.stdout, proc.stderr
            row["exit_code"] = proc.returncode
            raw = read_original(directory / (name + ".json"))
            row["receipt"] = fingerprint(raw)
            require(proc.returncode == 0, f"{name} exited {proc.returncode}")
            check_science(name, json.loads(raw), event)
            if name == "replay":
                row["reference_files"] = {filename: fingerprint(read_original(directory / filename))
                                          for filename in ("reference-qualification.json", "reference-repeat.json")}
            row["status"] = "PASS"
        except (OSError, KeyError, ValueError, TypeError) as exc:
            row["error"] = {"type": type(exc).__name__, "message": str(exc)}
        row.update(wall_ns=time.monotonic_ns() - start, stdout=original_output(stdout), stderr=original_output(stderr))
        print(name, row["status"], "exit", row["exit_code"], flush=True)
    if all(row["status"] == "PASS" for row in details["commands"].values()):
        details["status"] = "PASS"
    with (directory / STATUS).open("x", encoding="ascii") as stream:
        json.dump(details, stream, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    if args.preparation == "success":
        run_diagnostic(args.python.absolute(), directory, event)
    return details["status"] == "PASS"


def run_diagnostic(python, directory, event):
    """Collect a separate comparison matrix after the qualification status is sealed."""
    command = [str(python), "-I", "-B", "tools/r41_replay_diagnostic.py",
               "--revision", event["revision"], "--output", str(directory / "diagnostic-matrix.json")]
    diagnostic = {"execution_class": "NON_QUALIFYING_DIAGNOSTIC", "source": event, "argv": command}
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=120)
        diagnostic.update(exit_code=result.returncode, stdout=original_output(result.stdout),
                          stderr=original_output(result.stderr))
    except (OSError, subprocess.TimeoutExpired) as exc:
        diagnostic.update(exit_code=None, error=str(exc))
    with (directory / "diagnostic-command.json").open("x", encoding="ascii") as stream:
        json.dump(diagnostic, stream, ensure_ascii=True, sort_keys=True, allow_nan=False)
    print("Non-qualifying diagnostic exit", diagnostic["exit_code"], flush=True)


def verify(args):
    event = event_identity(args)
    details = json.loads(read_original(args.directory / STATUS))
    require(details["schema"] == "ASC-R41A04-HOSTED-QUALIFICATION-1" and details["source"] == event
            and details["preparation_outcome"] == "success" and details["status"] == "PASS"
            and set(details["commands"]) == set(GATES), "Hosted status/identity mismatch")
    for name in GATES:
        row = details["commands"][name]
        require(row["status"] == "PASS" and row["exit_code"] == 0, name + " hosted command failure")
        for key in ("stdout", "stderr"):
            output = row[key]
            raw = base64.b64decode(output["base64"], validate=True)
            require(original_output(raw) == output, name + " stream identity mismatch: " + key)
        raw = read_original(args.directory / (name + ".json"))
        require(fingerprint(raw) == row["receipt"], name + " receipt digest differs")
        check_science(name, json.loads(raw), event)
    print("Verified all four exact-revision qualification receipts")
    return True


def emit_files(directory, names, label):
    complete = True
    for name in names:
        try:
            raw = read_original(directory / name)
            packed = gzip.compress(raw, mtime=0)
            require(len(packed) <= LIMIT, "Compressed receipt exceeds bound: " + name)
        except (OSError, ValueError) as exc:
            print("Unavailable qualification receipt:", name, str(exc), file=sys.stderr)
            complete = False
            continue
        print(label + "_FILE", name, len(raw), fingerprint(raw)["sha256"], len(packed))
        for offset in range(0, len(packed), 3072):
            print(label + "_PART", name, offset // 3072, base64.b64encode(packed[offset:offset+3072]).decode("ascii"))
    return complete


def emit(args):
    complete = emit_files(args.directory, [STATUS, *(gate + ".json" for gate in GATES)], "ASC_R41A04")
    reference_complete = emit_files(args.directory, ["reference-qualification.json", "reference-repeat.json"],
                                    "ASC_R41B04")
    diagnostics = ("historical-mismatch.json", "diagnostic-command.json", "diagnostic-matrix.json")
    emit_files(args.directory, [name for name in diagnostics if (args.directory / name).is_file()], "ASC_R41B03")
    if (args.directory / "reference-repeat-mismatch.json").is_file():
        emit_files(args.directory, ["reference-repeat-mismatch.json"], "ASC_R41B04")
    return complete and reference_complete


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(dest="operation", required=True)
    for name in ("run", "verify", "emit"):
        command = sub.add_parser(name, allow_abbrev=False)
        command.add_argument("--directory", type=Path, required=True)
        if name == "run":
            command.add_argument("--python", type=Path, required=True)
            command.add_argument("--preparation", choices=("success", "failure", "skipped", "cancelled"), required=True)
        if name != "emit":
            command.add_argument("--revision", required=True)
            command.add_argument("--event", choices=("pull_request", "push"), required=True)
            command.add_argument("--run-id", type=int, required=True)
            command.add_argument("--attempt", type=int, required=True)
    args = cli.parse_args()
    return int(not {"run": run, "verify": verify, "emit": emit}[args.operation](args))


if __name__ == "__main__":
    sys.exit(main())
