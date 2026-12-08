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
import stat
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
REVIEW_HASH = "e8b6d9fef640990426c2d9d742e85d12bde4b83ae3b4eb9176804123e57d5f7f"
LOCK = ROOT / "requirements/numerical-evolution-linux-x86_64.txt"
SCHEMA = "ASC-NATIVE-SCIENCE-PREPARATION-2"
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


def inventory_record(digests, size):
    """Summarize relative wheel-member names and SHA-256 values in canonical order."""
    canonical = json.dumps(digests, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {"files": len(digests), "bytes": size, "sha256": sha(canonical)}


def dist_info(artifact):
    return f"{artifact['name']}-{artifact['version']}.dist-info"


def generated_metadata(artifact):
    # pip rewrites RECORD, and adds INSTALLER and REQUESTED. None is importable code.
    return {dist_info(artifact) + "/" + item for item in ("RECORD", "INSTALLER", "REQUESTED")}


def inspect(path, artifact):
    """Verify exact wheel and embedded metadata/notice bytes before installation."""
    with path.open("rb") as raw:
        if (path.name != artifact["filename"] or os.fstat(raw.fileno()).st_size != artifact["bytes"] or
                hashlib.file_digest(raw, "sha256").hexdigest() != artifact["sha256"]):
            raise ValueError("wheel identity mismatch")
    with ZipFile(path) as wheel:
        digests = {}
        size = 0
        excluded = generated_metadata(artifact)
        for member in wheel.infolist():
            if member.is_dir() or member.filename in excluded:
                continue
            with wheel.open(member) as stream:
                digests[member.filename] = hashlib.file_digest(stream, "sha256").hexdigest()
            size += member.file_size
        if inventory_record(digests, size) != artifact["installed_inventory"]:
            raise ValueError("wheel member inventory mismatch")
        expected = dict(artifact["wheel_notice_sha256"])
        expected[f"{artifact['name']}-{artifact['version']}.dist-info/METADATA"] = artifact["wheel_metadata_sha256"]
        for member, digest in expected.items():
            if sha(wheel.read(member)) != digest:
                raise ValueError("wheel metadata or license notice mismatch")


def installed_inventory(site, artifact):
    """Hash every installed package, bundled library and original dist-info member."""
    name = artifact["name"]
    expected = artifact["installed_inventory"]
    exclude = generated_metadata(artifact)
    digests = {}
    size = 0
    for root in (site / name, site / (name + ".libs"), site / dist_info(artifact)):
        if root.is_symlink() or not root.is_dir():
            raise ValueError("missing or linked package root")
        for directory, subdirs, files in os.walk(root):
            if any((Path(directory) / subdir).is_symlink() for subdir in subdirs):
                raise ValueError("unexpected directory link in installed wheel")
            for filename in files:
                path = Path(directory) / filename
                member = path.relative_to(site).as_posix()
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("nonregular installed wheel member")
                if member in exclude:
                    if (filename == "INSTALLER" and (info.st_size != 4 or path.read_bytes() != b"pip\n")
                            or filename == "REQUESTED" and info.st_size != 0
                            or filename == "RECORD" and not 0 < info.st_size <= 524288):
                        raise ValueError("unexpected installer metadata")
                    continue
                size += info.st_size
                if size > expected["bytes"] or len(digests) >= expected["files"]:
                    raise ValueError("extra installed wheel member or data")
                with path.open("rb") as stream:
                    digests[member] = hashlib.file_digest(stream, "sha256").hexdigest()
    record = inventory_record(digests, size)
    if record != expected:
        raise ValueError("installed wheel member mismatch")
    return record


def runtime_binary_identity():
    """Measure the trusted supervisor CPython executable and any mapped libpython."""
    libraries = {}
    for line in Path("/proc/self/maps").read_text().splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) == 6:
            path = Path(fields[5])
            if path.is_absolute() and path.name.startswith("libpython") and path.name not in libraries:
                with path.open("rb") as stream:
                    libraries[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    with open("/proc/self/exe", "rb") as stream:
        return {"executable_sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                "libpython_sha256": libraries}


def check_environment(python, artifacts, pip_version):
    """Compare the actual chosen venv on disk with the two independently pinned wheels."""
    verify_runtime(observed_runtime(), load("runtime.json"))
    python = Path(python).absolute()
    env = python.parent.parent
    if (python.name != "python" or python.parent.name != "bin" or python.parent.is_symlink()
            or not python.samefile("/proc/self/exe")):
        raise ValueError("trial requires a venv/bin/python linked to the verified interpreter")
    real_python = Path(sys._base_executable).resolve()
    config = env / "pyvenv.cfg"
    if (config.is_symlink() or not config.is_file() or config.stat().st_size > 16384
            or any((env / "bin" / f).exists() for f in ("pyvenv.cfg", "python._pth", "python3.14._pth"))):
        raise ValueError("unsupported virtual environment layout")
    settings = {}
    for line in config.read_text().splitlines():
        key, sep, value = line.partition("=")
        key = key.strip().lower()
        if not sep or key in settings:
            raise ValueError("invalid virtual environment metadata")
        settings[key] = value.strip()
    if (settings.get("include-system-site-packages", "").lower() != "false"
            or settings.get("version") != "3.14.10"
            or not Path(settings.get("home", "")).samefile(real_python.parent)
            or not Path(settings.get("executable", "")).samefile(real_python)):
        raise ValueError("different virtual environment base")
    site = env / "lib/python3.14/site-packages"
    if (any(p.is_symlink() for p in (env / "lib", site.parent, site)) or not site.is_dir()
            or ((env / "lib64").exists() and not (env / "lib64").samefile(env / "lib"))):
        raise ValueError("unsupported scientific site directory")
    if ({p.name for p in (env / "lib").iterdir()} != {"python3.14"} or
            {p.name for p in site.parent.iterdir()} != {"site-packages"}):
        raise ValueError("unexpected venv loader or standard-library search entry")
    allowed = {"pip", "pip-" + pip_version + ".dist-info"}
    for name, artifact in artifacts.items():
        allowed.update((name, name + ".libs", dist_info(artifact)))
    present = list(site.iterdir())
    if {p.name for p in present} != allowed or any(p.is_symlink() or not p.is_dir() for p in present):
        raise ValueError("unexpected import root, startup hook, or package")
    return {"packages": {name: installed_inventory(site, a) for name, a in artifacts.items()},
            "runtime_binaries": runtime_binary_identity()}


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
                "acquisition", "runtime", "system", "glibc", "observed", "installation", "preparation_ns", "status"}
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
    installed = receipt["installation"]
    expected_inventory = {name: a["installed_inventory"] for name, a in artifacts.items()}
    if (set(installed) != {"packages", "runtime_binaries"} or
            json.dumps(installed["packages"], sort_keys=True) != json.dumps(expected_inventory, sort_keys=True)):
        raise ValueError("installed content inventory mismatch")
    binaries = installed["runtime_binaries"]
    if (set(binaries) != {"executable_sha256", "libpython_sha256"}
            or not re.fullmatch(r"[a-f0-9]{64}", binaries["executable_sha256"])
            or not isinstance(binaries["libpython_sha256"], dict)
            or len(binaries["libpython_sha256"]) > 2
            or any(not re.fullmatch(r"libpython[.a-zA-Z0-9_-]{1,64}", name) or not re.fullmatch(r"[a-f0-9]{64}", value)
                   for name, value in binaries["libpython_sha256"].items())):
        raise ValueError("invalid runtime binary observation")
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
            # CPython derives pyvenv.cfg's home from the launcher directory. A PATH
            # symlink there can name a different directory from the verified base binary.
            base_python = Path(sys._base_executable).resolve(strict=True)
            subprocess.run([base_python, "-I", "-m", "venv", str(venv)], env=env, check=True, timeout=120)
            python = str(venv / "bin/python")
            pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
            subprocess.run([*pip, "install", "--quiet", "--no-compile", "--no-index", "--no-deps", "--only-binary=:all:",
                            "--require-hashes", "--find-links", temp, "-r", str(LOCK)], env=env, check=True, timeout=120)
            subprocess.run([*pip, "check"], env=env, check=True, stdout=subprocess.DEVNULL, timeout=30)
            info = json.loads(subprocess.check_output([python, "-I", "-B", "-c", IMPORT_PROBE], env=env, timeout=25))
            installation = check_environment(python, artifacts, info["versions"]["pip"])
            receipt = {"installation": installation, "schema": SCHEMA, "status": "PASS", "revision": producer, "sources_clean": clean,
                       "sources": inputs, "system": "Linux", "glibc": glibc, "runtime": runtime,
                       "manifest_sha256": REVIEW_HASH, "artifacts": artifact_bindings(artifacts), "observed": info,
                       "preparation_ns": perf_counter_ns() - start,
                       "acquisition": "EXACT_LOCAL_WHEELS" if wheel_dir else "REVIEWED_WHEEL_URLS"}
            verify(receipt)
            return receipt
        except BaseException:
            shutil.rmtree(venv)
            raise


def replay_file(path, revision=None, python=None):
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
    receipt = json.loads(data, object_pairs_hook=distinct, parse_constant=reject)
    result = verify(receipt, revision)
    if python is not None:
        observed = check_environment(python, reviewed_artifacts(), receipt["observed"]["versions"]["pip"])
        if observed != receipt["installation"]:
            raise ValueError("selected interpreter or installed dependency mismatch")
        result["live_environment"] = "MATCH"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--venv", type=Path, help="new environment path for the fixed numerical trials")
    mode.add_argument("--verify", type=Path, help="offline check of a previously produced receipt")
    parser.add_argument("--output", type=Path, help="new preparation receipt")
    parser.add_argument("--wheel-dir", type=Path, help="exact cached wheels for network-free setup")
    parser.add_argument("--check-environment", type=Path, help="also verify the actual selected venv/bin/python before use")
    parser.add_argument("--revision", help="require a clean receipt at this exact producer revision")
    args = parser.parse_args()
    if args.verify:
        if args.output or args.wheel_dir:
            parser.error("output and wheel-dir apply only to setup")
        try:
            result = replay_file(args.verify, args.revision, args.check_environment)
        except (KeyError, OSError, TypeError, ValueError, RecursionError, subprocess.SubprocessError):
            result = {"status": "INVALID", "execution_authenticity": "UNKNOWN"}
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == "VERIFIED" else 1
    else:
        if not args.output or args.revision or args.check_environment:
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
