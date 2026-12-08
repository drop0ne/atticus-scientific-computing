"""Prepare a fresh, two-wheel environment for fixed trusted numerical trials on Linux."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from time import perf_counter_ns
from urllib.request import urlopen
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_runtime import observed_runtime, verify_runtime
from validate_state import ROOT, load

REVIEW = ROOT / "evidence/numerical_evolution_001/artifacts.json"
REVIEW_HASH = "73435effab50098b2d7d90719d198a3819566ffca7bd6cb98967489bf2db4ac8"
LOCK = ROOT / "requirements/numerical-evolution-linux-x86_64.txt"
SCHEMA = "ASC-NATIVE-SCIENCE-PREPARATION-1"
THREADS = {"OPENBLAS_NUM_THREADS": "1", "OPENBLAS_DEFAULT_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "GOTO_NUM_THREADS": "1"}

# Only portable public versions and names are returned. The imports also test
# the dynamic loader against the actual two wheels and the local system ABI.
IMPORT_PROBE = """
import json
from importlib.metadata import distributions
from pathlib import Path
import numpy, scipy
from scipy.integrate import solve_ivp
print(json.dumps({
    'versions': {p.metadata['Name'].lower(): p.version for p in distributions()},
    'source_revisions': {p.__name__: p.version.git_revision for p in (numpy, scipy)},
    'solve_ivp_import': callable(solve_ivp),
    'threads_after_import': len(list(Path('/proc/self/task').iterdir())),
    'loaded_blas': sorted({Path(x.split()[-1]).name for x in Path('/proc/self/maps').read_text().splitlines()
                           if '/libscipy_openblas' in x})
}))
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def reviewed_artifacts():
    """Check the reviewed wheel hashes, requirement pins and PyPI publish subjects."""
    data = REVIEW.read_bytes()
    if sha(data) != REVIEW_HASH:
        raise ValueError("artifact review mismatch")
    artifacts = json.loads(data)
    lock_lines = [line for line in LOCK.read_text().splitlines() if line and not line.startswith("#")]
    expected = [f"{name}=={a['version']} --hash=sha256:{a['sha256']}" for name, a in artifacts.items()]
    if lock_lines != expected:
        raise ValueError("lock differs from reviewed artifacts")
    for a in artifacts.values():
        proof = (ROOT / a["provenance_file"]).read_bytes()
        if len(proof) != a["provenance_bytes"] or sha(proof) != a["provenance_sha256"]:
            raise ValueError("publisher proof mismatch")
        (bundle,) = json.loads(proof)["attestation_bundles"]
        (attestation,) = bundle["attestations"]
        statement = json.loads(base64.b64decode(attestation["envelope"]["statement"], validate=True))
        if (bundle["publisher"] != a["publisher"] or
                statement["subject"] != [{"name": a["filename"], "digest": {"sha256": a["sha256"]}}] or
                statement["predicateType"] != "https://docs.pypi.org/attestations/publish/v1"):
            raise ValueError("publisher or attested subject mismatch")
    return artifacts


def inspect(path, artifact):
    """Verify exact wheel and embedded metadata/notice bytes before installation."""
    with path.open("rb") as raw:
        if (path.name != artifact["filename"] or os.fstat(raw.fileno()).st_size != artifact["bytes"] or
                hashlib.file_digest(raw, "sha256").hexdigest() != artifact["sha256"]):
            raise ValueError("wheel identity mismatch")
    with ZipFile(path) as wheel:
        expected = dict(artifact["wheel_notice_sha256"])
        expected[f"{artifact['name']}-{artifact['version']}.dist-info/METADATA"] = artifact["wheel_metadata_sha256"]
        for member, digest in expected.items():
            if sha(wheel.read(member)) != digest:
                raise ValueError("wheel metadata or license notice mismatch")


def checked_inputs(artifacts):
    """Identify only the preparation sources needed for reproducing this receipt."""
    paths = [REVIEW, LOCK, Path(__file__).resolve(), ROOT / "tools/check_runtime.py",
             ROOT / "tools/validate_state.py", ROOT / "state/runtime.json"]
    paths.extend(ROOT / a["provenance_file"] for a in artifacts.values())
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}


def artifact_bindings(artifacts):
    return {n: {k: a[k] for k in ("filename", "sha256", "bytes", "publisher", "provenance_sha256")}
            for n, a in artifacts.items()}


def verify(receipt, revision=None):
    """Offline check immutable identities and internal agreement of preparation observations."""
    artifacts = reviewed_artifacts()
    required = {"schema", "revision", "sources", "sources_clean", "artifacts", "manifest_sha256",
                "acquisition", "runtime", "system", "glibc", "observed", "preparation_ns", "status"}
    if set(receipt) != required or receipt["schema"] != SCHEMA or receipt["status"] != "PASS":
        raise ValueError("invalid preparation receipt")
    producer = receipt["revision"]
    if not isinstance(producer, str) or not re.fullmatch(r"[0-9a-f]{40}", producer) or (revision and producer != revision):
        raise ValueError("producer revision mismatch")
    current = checked_inputs(artifacts)
    if (json.dumps(receipt["artifacts"], sort_keys=True) != json.dumps(artifact_bindings(artifacts), sort_keys=True) or
            receipt["manifest_sha256"] != REVIEW_HASH or
            set(receipt["sources"]) != set(current) or type(receipt["sources_clean"]) is not bool or
            receipt["acquisition"] not in ("REVIEWED_WHEEL_URLS", "EXACT_LOCAL_WHEELS") or
            receipt["system"] != "Linux" or not re.fullmatch(r"[0-9]+\.[0-9]+", receipt["glibc"]) or
            tuple(map(int, receipt["glibc"].split("."))) < (2, 27)):
        raise ValueError("artifact, source set, or platform mismatch")
    if revision or receipt["sources_clean"]:
        for name, digest in receipt["sources"].items():
            blob = subprocess.check_output(["git", "show", f"{producer}:{name}"], cwd=ROOT, stderr=subprocess.DEVNULL)
            if sha(blob) != digest:
                raise ValueError("producer source mismatch")
        if not receipt["sources_clean"]:
            raise ValueError("archival preparation requires clean sources")
    elif receipt["sources"] != current:
        raise ValueError("working source digest mismatch")
    runtime = verify_runtime(receipt["runtime"], load("runtime.json"))
    if receipt["runtime"] != runtime:
        raise ValueError("runtime observation mismatch")
    info = receipt["observed"]
    expected_versions = {n: a["version"] for n, a in artifacts.items()}
    versions = dict(info["versions"])
    pip_version = versions.pop("pip", None)
    expected_blas = sorted(Path(member).name for a in artifacts.values()
                           for member in a["bundled_native_libraries"] if "openblas" in member)
    if (set(info) != {"versions", "source_revisions", "solve_ivp_import", "threads_after_import", "loaded_blas"} or
            not isinstance(pip_version, str) or not re.fullmatch(r"[0-9]+(\.[0-9]+)+", pip_version) or
            versions != expected_versions or info["solve_ivp_import"] is not True or
            type(info["threads_after_import"]) is not int or info["threads_after_import"] != 1 or
            info["source_revisions"] != {n: a["source_revision_reported_by_wheel"] for n, a in artifacts.items()} or
            info["loaded_blas"] != expected_blas or type(receipt["preparation_ns"]) is not int or
            receipt["preparation_ns"] <= 0):
        raise ValueError("invalid native installation observation")
    return {"status": "VERIFIED", "packages": expected_versions, "execution_authenticity": "UNKNOWN"}


def prepare(venv, wheel_dir):
    """Inspect two exact wheels, install into a new venv, then probe the installed native pair."""
    start = perf_counter_ns()
    artifacts = reviewed_artifacts()
    runtime = verify_runtime(observed_runtime(), load("runtime.json"))
    libc, glibc = platform.libc_ver()
    if sys.platform != "linux" or libc != "glibc" or tuple(map(int, glibc.split(".")[:2])) < (2, 27):
        raise ValueError("standard Linux x86-64 glibc 2.27 or later required")
    inputs = checked_inputs(artifacts)
    producer = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    clean = not subprocess.check_output(["git", "status", "--porcelain", "--", *inputs], cwd=ROOT)
    venv = venv.absolute()
    with tempfile.TemporaryDirectory(prefix="asc-science-wheels-") as temp:
        root = Path(temp)
        env = {"PATH": os.defpath, "HOME": temp, "TMPDIR": temp, "LC_ALL": "C", "PIP_CONFIG_FILE": os.devnull, **THREADS}
        libdir, libname = (sysconfig.get_config_var(k) for k in ("LIBDIR", "LDLIBRARY"))
        if libdir and libname and Path(libdir).is_absolute() and (Path(libdir) / libname).is_file():
            env["LD_LIBRARY_PATH"] = libdir
        for artifact in artifacts.values():
            path = root / artifact["filename"]
            with ((wheel_dir / path.name).open("rb") if wheel_dir else urlopen(artifact["url"], timeout=60)) as source:
                path.write_bytes(source.read(artifact["bytes"] + 1))
            inspect(path, artifact)
        # Reserve the output exclusively. A failed install may remove only this new environment.
        venv.mkdir()
        try:
            subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], env=env, check=True, timeout=120)
            python = str(venv / "bin/python")
            pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
            subprocess.run([*pip, "install", "--quiet", "--no-index", "--no-deps", "--only-binary=:all:",
                            "--require-hashes", "--find-links", temp, "-r", str(LOCK)], env=env, check=True, timeout=120)
            subprocess.run([*pip, "check"], env=env, check=True, stdout=subprocess.DEVNULL, timeout=30)
            info = json.loads(subprocess.check_output([python, "-I", "-B", "-c", IMPORT_PROBE], env=env, timeout=25))
            receipt = {"schema": SCHEMA, "status": "PASS", "revision": producer, "sources_clean": clean,
                       "sources": inputs, "system": "Linux", "glibc": glibc, "runtime": runtime,
                       "manifest_sha256": REVIEW_HASH, "artifacts": artifact_bindings(artifacts), "observed": info,
                       "preparation_ns": perf_counter_ns() - start,
                       "acquisition": "EXACT_LOCAL_WHEELS" if wheel_dir else "REVIEWED_WHEEL_URLS"}
            verify(receipt)
            return receipt
        except BaseException:
            shutil.rmtree(venv)
            raise


def replay_file(path, revision=None):
    """Read at most 64 KiB of preparation evidence and reject ambiguous JSON objects."""
    def distinct(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    def reject(value):
        raise ValueError("nonfinite JSON number")

    with path.open("rb") as source:
        data = source.read(65537)
    if len(data) > 65536:
        raise ValueError("preparation receipt exceeds bound")
    return verify(json.loads(data, object_pairs_hook=distinct, parse_constant=reject), revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--venv", type=Path, help="new environment path for the fixed numerical trials")
    mode.add_argument("--verify", type=Path, help="offline check of a previously produced receipt")
    parser.add_argument("--output", type=Path, help="new preparation receipt")
    parser.add_argument("--wheel-dir", type=Path, help="exact cached wheels for network-free setup")
    parser.add_argument("--revision", help="require a clean receipt at this exact producer revision")
    args = parser.parse_args()
    if args.verify:
        if args.output or args.wheel_dir:
            parser.error("output and wheel-dir apply only to setup")
        try:
            result = replay_file(args.verify, args.revision)
        except (KeyError, OSError, TypeError, ValueError, RecursionError, subprocess.SubprocessError):
            result = {"status": "INVALID", "execution_authenticity": "UNKNOWN"}
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "VERIFIED" else 1
    else:
        if not args.output or args.revision:
            parser.error("setup requires --output and derives its own revision")
        with args.output.open("x", encoding="utf-8") as out:
            try:
                receipt = prepare(args.venv, args.wheel_dir)
                json.dump(receipt, out, allow_nan=False, sort_keys=True, indent=2)
                out.write("\n")
            except BaseException:
                args.output.unlink(missing_ok=True)
                raise
        print(json.dumps({"schema": SCHEMA, "status": receipt["status"], "sha256": sha(args.output.read_bytes())}))


if __name__ == "__main__":
    sys.exit(main())
