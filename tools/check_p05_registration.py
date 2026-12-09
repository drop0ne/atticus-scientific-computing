"""Resolve immutable P05 inputs and the exact producer source identities before computation."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.numerical_cycle import R39_OPERATIONS as OPERATIONS
from tools.run_native_science import R39_ENVELOPE as ENVELOPE, SCHEMA_OPERATIONS, input_paths, source_matches
from trials.unequal_copula_operations import STUDENT_T_FAMILY_OPERATIONS

REGISTRATION = "state/unequal_student_preregistration.json"
REGISTRATION_SHA256 = "ca57a927d0dfcb80063f73dc6d1150a6d10ce1b0dac0d045429a4a3d86928346"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def eager_imports(path):
    """Identify repository imports evaluated while loading a bound module, without importing it."""
    pending = [ast.parse((ROOT / path).read_bytes())]
    local = set()
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            parents = list(Path(path).parts[:-1])
            prefix = parents[:len(parents) - node.level + 1] if node.level else []
            if node.module:
                prefix += node.module.split(".")
            base = ".".join(prefix)
            names = [base, *(base + "." + alias.name for alias in node.names)]
        for name in names:
            stem = Path(*name.split("."))
            if not stem.parts or stem.parts[0] not in ("asc", "trials", "tools"):
                continue
            for source in (stem.with_suffix(".py"), stem / "__init__.py"):
                if (ROOT / source).is_file():
                    local.add(source.as_posix())
        pending.extend(ast.iter_child_nodes(node))
    return local


def check_imports(selectors):
    """Catch omitted eager code for any role. Dynamic operation and data paths are declared separately."""
    observed = {}
    for selector, paths in selectors.items():
        required = set()
        for path in paths:
            if path.endswith(".py"):
                if path not in observed:
                    observed[path] = eager_imports(path)
                required.update(observed[path])
        missing = sorted(required.difference(paths))
        if missing:
            raise ValueError(f"unbound eager import(s) for {selector}: {missing}")


def check(revision):
    """Compare bounded fixture and reference bytes and every reviewed path to the named Git tree."""
    if revision != git("rev-parse", "HEAD") or git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Registration requires a clean checkout at the named producer")
    data = (ROOT / REGISTRATION).read_bytes()
    if hashlib.sha256(data).hexdigest() != REGISTRATION_SHA256:
        raise ValueError("Changed preregistration")
    record = json.loads(data)
    if (list(OPERATIONS) != record["order"]["cycle"] or
            list(STUDENT_T_FAMILY_OPERATIONS) != record["order"]["family"]):
        raise ValueError("Selector order differs from preregistration")
    registered_at = git("log", "--diff-filter=A", "--format=%H", revision, "--", REGISTRATION).splitlines()
    if len(registered_at) != 1 or registered_at == [revision]:
        raise ValueError("Registration must precede the implementation producer")
    if set(SCHEMA_OPERATIONS[ENVELOPE]) != set(OPERATIONS):
        raise ValueError("Cycle and native routing disagree")
    reference_bytes = 0
    for item in record["files"]:
        with (ROOT / item["destination"]).open("rb") as reader:
            raw = reader.read(item["read_limit_bytes"] + 1)
        if (len(raw) != item["bytes"] or len(raw) > item["read_limit_bytes"]
                or hashlib.sha256(raw).hexdigest() != item["sha256"]):
            raise ValueError("Changed registered input " + item["destination"])
        if item["scope"] == "VERIFIER_ONLY_REFERENCE_OR_STRUCTURE":
            reference_bytes += len(raw)
    if reference_bytes != 523834 or reference_bytes > record["reference_budget_bytes"]:
        raise ValueError("Reference budget mismatch")

    role_paths = {role: sorted(input_paths(role, ENVELOPE)) for role in OPERATIONS}
    check_imports(role_paths)
    paths = sorted({p for selected in role_paths.values() for p in selected})
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}
    if not source_matches(revision, hashes, paths):
        raise ValueError("Actual worktree sources differ from producer objects")
    return {"schema": "ASC-P05-PRODUCER-SOURCE-AUDIT-1", "revision": revision,
            "tree": git("rev-parse", "HEAD^{tree}"), "registration": registered_at[0], "registration_sha256": REGISTRATION_SHA256,
            "reference_bytes": reference_bytes, "paths_by_operation": role_paths, "sha256": hashes,
            "status": "VERIFIED_BEFORE_CANDIDATE_EXECUTION"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = check(args.revision)
    with args.output.open("x", encoding="ascii") as handle:
        json.dump(receipt, handle, sort_keys=True, separators=(",", ":"))
        handle.write("\n")
    print("Verified", len(receipt["sha256"]), "source files across", len(OPERATIONS), "selectors")
