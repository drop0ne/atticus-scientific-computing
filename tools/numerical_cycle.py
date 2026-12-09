"""Run or replay the fixed Linux numerical and physical fixtures in a reviewed source checkout."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from trials.layered_elliptical_operations import ELLIPTICAL_OPERATIONS, LAYERED_OPERATIONS
from trials.interface_operations import INTERFACE_OPERATIONS
from trials.r38_operations import COPULA_OPERATIONS, NONSEPARABLE_OPERATIONS
from trials.spatial_operations import PLATE_OPERATIONS
from trials.unequal_copula_operations import (STUDENT_T_FAMILY_OPERATIONS, STUDENT_T_OPERATIONS,
                                             UNEQUAL_OPERATIONS)

R35_OPERATIONS = ("controls", "dense", "evolution", "sparse", "heat")
R35_FILES = ("preparation.json", *(op + ".json" for op in R35_OPERATIONS), "startup.json")
R36_OPERATIONS = (*R35_OPERATIONS, "asymmetric", "spatial_controls", *PLATE_OPERATIONS)
R36_FILES = ("preparation.json", *(op + ".json" for op in R36_OPERATIONS), "startup.json")
R37_OPERATIONS = (*R36_OPERATIONS, *INTERFACE_OPERATIONS, "interface_controls", "thermal_poisson", "statistics")
SUPPLEMENTAL_FILES = ("synthetic_measurement.json", "readiness.json", "startup.json")
R37_FILES = ("preparation.json", *(op + ".json" for op in R37_OPERATIONS), *SUPPLEMENTAL_FILES)
R38_OPERATIONS = (*R37_OPERATIONS, *NONSEPARABLE_OPERATIONS, *COPULA_OPERATIONS)
R38_FILES = ("preparation.json", *(op + ".json" for op in R38_OPERATIONS), *SUPPLEMENTAL_FILES)
R39_OPERATIONS = (*R38_OPERATIONS, *UNEQUAL_OPERATIONS, *STUDENT_T_OPERATIONS, "unequal_controls")
R39_FILES = ("preparation.json", *(op + ".json" for op in R39_OPERATIONS), *SUPPLEMENTAL_FILES)
OPERATIONS = (*R39_OPERATIONS, *LAYERED_OPERATIONS, "layered_controls", *ELLIPTICAL_OPERATIONS)
FILES = ("preparation.json", *(op + ".json" for op in OPERATIONS), *SUPPLEMENTAL_FILES)
MAX_CAPTURE_BYTES = 2 * 1024 * 1024


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def identity(path):
    size = path.stat().st_size
    if not 0 < size <= MAX_CAPTURE_BYTES:
        raise ValueError(f"capture size out of bounds: {path.name}")
    return {"bytes": size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def read(path):
    identity(path)
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate capture field")
        return obj

    def nonfinite(number):
        raise ValueError("nonfinite capture field")

    return json.loads(path.read_bytes(), object_pairs_hook=unique, parse_constant=nonfinite)


def run_tool(name, *args, python=sys.executable):
    subprocess.run([python, "-I", "-B", ROOT / "tools" / name, *args], cwd=ROOT, check=True)


def verify_operation(directory, op, revision):
    """Bind the expected operation and verify native evidence before replaying its mathematics."""
    path = directory / (op + ".json")
    receipt = read(path)
    if (receipt.get("status") != "PASS" or receipt.get("operation") != op or
            receipt.get("source", {}).get("revision") != revision):
        raise ValueError(f"wrong disposition, operation or producer: {op}")
    run_tool("run_native_science.py", "--verify", path, "--revision", revision)
    if op in ("controls", "spatial_controls", "interface_controls", "unequal_controls", "layered_controls"):
        return
    if op in LAYERED_OPERATIONS:
        from tools.verify_layered_thermal import verify as verify_layered
        verify_layered(receipt["result"], op)
        return
    if op in ELLIPTICAL_OPERATIONS:
        from tools.verify_elliptical_conditioning import verify as verify_elliptical
        verify_elliptical(receipt["result"], op)
        return
    if op in UNEQUAL_OPERATIONS:
        from tools.verify_unequal_diffusivity import verify as verify_unequal
        verify_unequal(receipt["result"], op)
        return
    if op in STUDENT_T_OPERATIONS:
        from tools.verify_student_t_copula import verify as verify_student_t
        verify_student_t(receipt["result"], op)
        return
    if op in NONSEPARABLE_OPERATIONS:
        from tools.verify_nonseparable_heat import verify as verify_heat
        verify_heat(receipt["result"], op)
        return
    if op in COPULA_OPERATIONS:
        from tools.verify_gaussian_copula import verify as verify_copula
        verify_copula(receipt["result"], op)
        return
    if op in INTERFACE_OPERATIONS:
        from tools.verify_thermal_interface import verify as verify_interface
        verify_interface(receipt["result"], op)
        return
    if op == "thermal_poisson":
        from tools.verify_thermal_poisson import verify as verify_poisson
        verify_poisson(receipt["result"])
        return
    if op == "statistics":
        from tools.verify_statistical_foundations import verify as verify_statistics
        verify_statistics(receipt["result"])
        return
    if op in PLATE_OPERATIONS:
        from tools.verify_heat_plate import verify as verify_plate
        verify_plate(receipt["result"], op)
        return
    if op == "asymmetric":
        from tools.verify_asymmetric_rod import verify as verify_rod
        verify_rod(receipt["result"])
        return
    verifier = {"dense": "verify_dense_scaled.py", "evolution": "verify_time_evolution.py",
                "sparse": "verify_sparse_stencil.py", "heat": "verify_heat_rod.py"}[op]
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "result.json"
        raw.write_text(json.dumps(receipt["result"], allow_nan=False), encoding="utf-8")
        run_tool(verifier, raw)


def verify_study(directory, name, operations, verifier):
    """Require the complete independently bound partition set for one fixed study."""
    results = {op: read(directory / (op + ".json"))["result"] for op in operations}
    report = verifier(results)
    print(json.dumps({name + "_study": report}, sort_keys=True, allow_nan=False))
    if report.get("status") != "PASS":
        raise ValueError(f"{name}: {report.get('status')}")


def verify_spatial_studies(directory):
    """Replay the R36 plate and R37 interface refinements before the steady Poisson gate."""
    from tools.verify_heat_plate import verify_study as plate
    from tools.verify_thermal_interface import verify_study as interface
    for name, operations, verifier in (("plate", PLATE_OPERATIONS, plate), ("interface", INTERFACE_OPERATIONS, interface)):
        verify_study(directory, name, operations, verifier)


def verify_r38_studies(directory):
    """Replay the nonseparable field refinements and all three signed copula cases."""
    from tools.verify_nonseparable_heat import verify_study as heat
    from tools.verify_gaussian_copula import verify_study as copula
    verify_study(directory, "nonseparable", NONSEPARABLE_OPERATIONS, heat)
    verify_study(directory, "copula", COPULA_OPERATIONS, copula)


def verify_successor_studies(directory):
    """Apply the registered full-study criteria after independently verifying each receipt."""
    from tools.verify_student_t_copula import verify_study as student_t
    from tools.verify_unequal_diffusivity import verify_study as unequal
    verify_study(directory, "unequal_diffusivity", UNEQUAL_OPERATIONS, unequal)
    verify_study(directory, "student_t_copula", STUDENT_T_FAMILY_OPERATIONS, student_t)
    from tools.verify_elliptical_conditioning import verify_study as elliptical
    from tools.verify_layered_thermal import verify_study as layered
    verify_study(directory, "layered_thermal", LAYERED_OPERATIONS, layered)
    verify_study(directory, "elliptical_conditioning", ELLIPTICAL_OPERATIONS, elliptical)


def verify(directory, revision):
    """Check original bytes, producer tree and all scientific and control verifiers."""
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected a full producer commit")
    manifest = read(directory / "manifest.json")
    tree = git("rev-parse", revision + "^{tree}")
    # Verifier programs are taken from the independently obtained producer checkout.
    if (git("rev-parse", "HEAD^{tree}") != tree or git("status", "--porcelain", "--untracked-files=normal",
            "--", "asc", "tools", "trials", "requirements") or
            set(manifest) != {"schema", "revision", "tree", "system", "architecture", "captures",
                              "ordinary_dispatch", "execution_authenticity_on_replay"} or
            (manifest["system"], manifest["architecture"]) != ("Linux", "x86_64") or
            manifest.get("schema") != "ASC-NUMERICAL-CYCLE-7" or manifest.get("revision") != revision or
            manifest.get("tree") != tree or manifest.get("ordinary_dispatch") is not False or
            manifest.get("execution_authenticity_on_replay") != "UNKNOWN" or
            manifest.get("captures") != {name: identity(directory / name) for name in FILES}):
        raise ValueError("producer, source checkout, capture or admission mismatch")
    run_tool("prepare_numerical_evolution.py", "--verify", directory / FILES[0], "--revision", revision)
    for op in OPERATIONS:
        verify_operation(directory, op, revision)
    verify_spatial_studies(directory)
    verify_r38_studies(directory)
    verify_successor_studies(directory)
    run_tool("synthetic_measurement_trial.py", "verify", "--statistics", directory / "statistics.json",
             "--revision", revision, "--input", directory / "synthetic_measurement.json")
    run_tool("measure_exact_readiness.py", "--verify", directory / "readiness.json", "--revision", revision)
    startup = read(directory / "startup.json")
    if startup.get("checkout_revision") != revision or startup.get("source_paths_clean") is not True:
        raise ValueError("startup observation producer mismatch")
    run_tool("measure_runtime_startup.py", "--verify", directory / "startup.json", "--revision", revision)
    return manifest


def run(directory, python, prep):
    """Run the fixed sequence and preserve partial captures on any failed gate."""
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("a clean producer checkout is required")
    directory.mkdir(parents=True, exist_ok=False)
    revision = git("rev-parse", "HEAD")
    from tools.check_r40_registration import check
    producer = check(revision)
    print(json.dumps({"producer": revision, "registration": producer["registration"],
                      "source_manifest_sha256": hashlib.sha256(
                          json.dumps(producer, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()},
                     sort_keys=True), flush=True)
    shutil.copyfile(prep, directory / "preparation.json")
    run_tool("prepare_numerical_evolution.py", "--verify", directory / "preparation.json", "--revision", revision,
             "--check-environment", python)
    for op in OPERATIONS:
        if op == "thermal_poisson":
            verify_spatial_studies(directory)
        path = directory / (op + ".json")
        run_tool("run_native_science.py", "--python", python, "--operation", op, "--output", path)
        verify_operation(directory, op, revision)
    verify_r38_studies(directory)
    verify_successor_studies(directory)
    run_tool("synthetic_measurement_trial.py", "run", "--statistics", directory / "statistics.json",
             "--revision", revision, "--output", directory / "synthetic_measurement.json")
    run_tool("measure_exact_readiness.py", "--output", directory / "readiness.json")
    run_tool("measure_runtime_startup.py", "--output", directory / "startup.json", python=python)
    manifest = {
        "schema": "ASC-NUMERICAL-CYCLE-7", "revision": revision, "tree": git("rev-parse", "HEAD^{tree}"),
        "system": platform.system(), "architecture": platform.machine(),
        "captures": {name: identity(directory / name) for name in FILES},
        "ordinary_dispatch": False, "execution_authenticity_on_replay": "UNKNOWN",
    }
    with (directory / "manifest.json").open("x", encoding="ascii") as stream:
        json.dump(manifest, stream, sort_keys=True, indent=2)
        stream.write("\n")
    return manifest


def emit(directory, *, devkit=False, cycle="R40"):
    """Publish lossless bounded fragments for independent recovery from CI job logs."""
    inventories = {"R38": (R38_FILES, "ASC-NUMERICAL-CYCLE-5"), "R39": (R39_FILES, "ASC-NUMERICAL-CYCLE-6"),
                   "R40": (FILES, "ASC-NUMERICAL-CYCLE-7")}
    inventory, schema = inventories[cycle]
    if not devkit and (directory / "manifest.json").is_file():
        if read(directory / "manifest.json")["schema"] != schema:
            raise ValueError("emission label and cycle schema disagree")
    names = ("qualification.json",) if devkit else (*inventory, "manifest.json")
    label = "ASC_" + cycle + ("_DEVKIT" if devkit else "")
    for name in names:
        path = directory / name
        if not path.exists():
            continue
        info = identity(path)
        packed = gzip.compress(path.read_bytes(), mtime=0)
        print(label + "_FILE", name, info["bytes"], info["sha256"], len(packed))
        for offset in range(0, len(packed), 3072):
            print(label + "_PART", name, offset // 3072,
                  base64.b64encode(packed[offset:offset + 3072]).decode("ascii"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "verify", "emit", "emit-devkit"):
        sub = commands.add_parser(command, allow_abbrev=False)
        sub.add_argument("--directory", type=Path, required=True)
        if command in ("emit", "emit-devkit"):
            sub.add_argument("--cycle", choices=("R38", "R39", "R40"), default="R40")
        if command == "run":
            sub.add_argument("--python", type=Path, required=True, help="prepared interpreter; preserve venv symlink")
            sub.add_argument("--preparation", type=Path, required=True)
        if command == "verify":
            sub.add_argument("--revision", required=True)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.command in ("emit", "emit-devkit"):
        emit(directory, devkit=args.command == "emit-devkit", cycle=args.cycle)
        return
    start = time.perf_counter_ns()
    if args.command == "run":
        manifest = run(directory, args.python.absolute(), args.preparation)
    else:
        manifest = verify(directory, args.revision)
    print(json.dumps({"command": args.command, "status": "PASS", "elapsed_ns": time.perf_counter_ns() - start,
                      "revision": manifest["revision"], "captures": manifest["captures"]}, sort_keys=True))


if __name__ == "__main__":
    main()
