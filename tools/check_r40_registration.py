"""Bind staged R40 inputs and reviewed selector closures, before any native candidate executes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.contracts import unique_object
from tools.check_p05_registration import REGISTRATION as R39_REGISTRATION, REGISTRATION_SHA256 as R39_SHA, check_imports
from tools.run_native_science import ENVELOPE, OPERATIONS, git, input_paths, need, source_matches
from trials.layered_elliptical_operations import ELLIPTICAL_OPERATIONS, LAYERED_TRANSIENT_OPERATIONS

REGISTRATION = "state/component_registration_r40.json"
INITIAL_REVISION = "bf62c22d21fdd36148cea88b2dc63bbafb5ddf6b"
INITIAL_SHA = "585c50e7686509ad5d6c525d203a79478b4bfc2a1eff66976082718a67b9f1b2"
TRANSIENT = "state/layered_transient_registration.json"
TRANSIENT_REVISION = "f1f1b8c87b9c220bf1b857e17f644946c4c8a1e8"
TRANSIENT_SHA = "892a641aa940b0e59c82c54b0c268a16f345432e7a008317c25b360299927cf3"


def checked_file(path, maximum, expected_sha):
    with (ROOT / path).open("rb") as stream:
        raw = stream.read(maximum + 1)
    need(0 < len(raw) <= maximum and hashlib.sha256(raw).hexdigest() == expected_sha,
         "registered file differs: " + path)
    return raw


def checked_record(path, introducer, sha, revision):
    """Check receipt ancestry and exact raw fixture, reference and acceptance bytes."""
    need(git("log", "--diff-filter=A", "--format=%H", revision, "--", path).splitlines() == [introducer]
         and introducer != revision, "registration must precede producer")
    raw = checked_file(path, 65536, sha)
    record = json.loads(raw, object_pairs_hook=unique_object)
    for item in record["files"]:
        data = checked_file(item["path"], item["read_limit_bytes"], item["sha256"])
        need(len(data) == item["bytes"], "registered size differs: " + item["path"])
    return record


def check(revision, selector=None):
    """Compute source hashes from a clean worktree and compare to immutable Git object bytes."""
    need(revision == git("rev-parse", "HEAD") and not git("status", "--porcelain", "--untracked-files=all"),
         "source audit requires clean exact producer")
    need(selector in (*OPERATIONS, None, "statistics-family"), "unregistered selector")
    operations = OPERATIONS if selector is None else (ELLIPTICAL_OPERATIONS if selector == "statistics-family" else (selector,))
    registration = checked_record(REGISTRATION, INITIAL_REVISION, INITIAL_SHA, revision)
    if selector is None:
        prior = json.loads(checked_file(R39_REGISTRATION, 65536, R39_SHA), object_pairs_hook=unique_object)
        historical_reference_bytes = 0
        for item in prior["files"]:
            data = checked_file(item["destination"], item["read_limit_bytes"], item["sha256"])
            need(len(data) == item["bytes"], "historical registered size mismatch")
            if item["scope"] == "VERIFIER_ONLY_REFERENCE_OR_STRUCTURE":
                historical_reference_bytes += len(data)
        need(historical_reference_bytes == 523834 <= prior["reference_budget_bytes"], "historical reference budget")
        contract = json.loads((ROOT / "state/component_native_archive_contract.json").read_bytes())
        need(list(operations) == contract["cycle_operations"], "cycle order differs from registration")
    need(registration["production_enabled"] is False and registration["ordinary_native_dispatch"] is False,
         "incorrect registration scope")
    transient = any(op in (*LAYERED_TRANSIENT_OPERATIONS, "layered_controls") for op in operations)
    if transient:
        later = checked_record(TRANSIENT, TRANSIENT_REVISION, TRANSIENT_SHA, revision)
        anchor = later["steady_acceptance"]
        steady_producer = anchor["producer"]
        need(anchor["registration"] == INITIAL_REVISION and later["threshold_changes_after_observation"] is False,
             "uncertain steady acceptance or changed transient criteria")
        subprocess.run(["git", "merge-base", "--is-ancestor", steady_producer, TRANSIENT_REVISION], cwd=ROOT, check=True)
        receipt = json.loads(checked_file(anchor["evidence"], 196608, anchor["sha256"]), object_pairs_hook=unique_object)
        need(receipt["source"]["revision"] == steady_producer and receipt["operation"] == "layered_steady"
             and receipt["status"] == "PASS" and receipt["source"]["clean"] is True, "steady gate binding")
        from tools.run_native_science import verify
        verify(receipt, steady_producer)
    paths_by_role = {op: sorted(input_paths(op, ENVELOPE)) for op in operations}
    check_imports(paths_by_role)
    paths = sorted(set().union(*paths_by_role.values()))
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    need(source_matches(revision, hashes, paths), "dirty or missing producer source")
    return {"transient_registration": TRANSIENT_REVISION if transient else None,
            "transient_registration_sha256": TRANSIENT_SHA if transient else None,
            "schema": "ASC-R40-PRODUCER-SOURCE-AUDIT-1", "revision": revision, "tree": git("rev-parse", "HEAD^{tree}"),
            "registration": INITIAL_REVISION, "registration_sha256": INITIAL_SHA, "paths_by_operation": paths_by_role,
            "sha256": hashes, "status": "VERIFIED_BEFORE_CANDIDATE_EXECUTION"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--operation", choices=(*OPERATIONS, "statistics-family"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        receipt = check(args.revision, args.operation)
        with args.output.open("x", encoding="ascii") as stream:
            json.dump(receipt, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
        print("Bound", len(receipt["sha256"]), "sources for", len(receipt["paths_by_operation"]), "selectors")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, str(exc) + "\n")
