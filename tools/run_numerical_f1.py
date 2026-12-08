"""Verify, install and exercise one pinned native wheel in a disposable trusted Linux trial."""
import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig
import tempfile
from time import perf_counter_ns
from urllib.request import urlopen
from zipfile import ZipFile

from check_runtime import observed_runtime, verify_runtime
from validate_state import ROOT, load

NAME = "numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
SOURCE = "https://files.pythonhosted.org/packages/a4/1f/fcdce1061fba2bfb2e9bfda01fbd8132d5f7522a4f7c8e2b2f629d54ee38/" + NAME
DIGEST = "c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe"
SIZE = 15718051
NOTICES = "7e8a10e6e8dd8c2f3371f02d4d641cab84537f4f306d6866888a5ab613ff6d7c"
LOCK = ROOT / "requirements/numerical-f1-linux-x86_64.txt"
TARGET = ROOT / "trials/numerical_f1.py"
CPU_SECONDS = 10
MEMORY_BYTES = 512 * 1024 * 1024
WALL_SECONDS = 25
MAX_OUTPUT_BYTES = 65536
PROVENANCE = ROOT / "evidence/numerical_f1_001/pypi_provenance.json"
PROOF_DIGEST = "aa32f4377b8fbd127376e04a23c79b84e405a35e13083868da13f89ba9dc646b"


def inspect_wheel(path):
    """Bind the exact artifact, native ABI, dependency metadata and bundled notices."""
    with path.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != SIZE:
            raise ValueError("wheel size mismatch")
        digest = hashlib.file_digest(stream, "sha256")
    if digest.hexdigest() != DIGEST or path.name != NAME:
        raise ValueError("wheel identity mismatch")
    prefix = "numpy-2.5.5.dist-info/"
    with ZipFile(path) as archive:
        metadata = BytesParser().parsebytes(archive.read(prefix + "METADATA"))
        wheel = BytesParser().parsebytes(archive.read(prefix + "WHEEL"))
        notices = {n.removeprefix(prefix + "licenses/"): hashlib.sha256(archive.read(n)).hexdigest()
                   for n in archive.namelist() if n.startswith(prefix + "licenses/") and not n.endswith("/")}
        library_files = [n for n in archive.namelist() if n.startswith("numpy.libs/") and n.endswith(".so")]
    notice_digest = hashlib.sha256(json.dumps(notices, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    tags = wheel.get_all("Tag")
    if (metadata["Name"] != "numpy" or metadata["Version"] != "2.5.5" or metadata.get_all("Requires-Dist") or
            set(metadata.get_all("License-File")) != set(notices) or notice_digest != NOTICES or
            wheel["Root-Is-Purelib"] != "false" or set(tags) != {"cp314-cp314-manylinux_2_27_x86_64", "cp314-cp314-manylinux_2_28_x86_64"}):
        raise ValueError("native wheel metadata or license inventory mismatch")
    return {"filename": path.name, "sha256": digest.hexdigest(), "bytes": SIZE, "source_url": SOURCE,
            "abi_tags": tags, "required_python_distributions": [], "license_expression": metadata["License-Expression"],
            "license_inventory_sha256": notice_digest, "license_files": notices, "bundled_native_libraries": library_files}


def child_limits():
    """Set inherited hard limits before executing the trusted native trial."""
    import resource
    for limit, value in ((resource.RLIMIT_AS, MEMORY_BYTES), (resource.RLIMIT_CPU, CPU_SECONDS),
                         (resource.RLIMIT_FSIZE, MAX_OUTPUT_BYTES), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(limit, (value, value))


def source_identity():
    """Identify the checked out revision and any differences affecting recorded sources."""
    paths = [LOCK, TARGET, Path(__file__).resolve(), PROVENANCE, ROOT / "tools/check_runtime.py",
             ROOT / "tools/validate_state.py", ROOT / "state/runtime.json", *sorted((ROOT / "asc").glob("*.py"))]
    names = [str(p.relative_to(ROOT)) for p in paths]
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    return {"revision": git("rev-parse", "HEAD"),
            "recorded_inputs_clean": not git("status", "--porcelain", "--", *names),
            "sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in zip(names, paths)}}


def run_native(python, root, env):
    """Capture a bounded diagnostic for abnormal exit, timeout or malformed child output."""
    stdout = root / "stdout"
    stderr = root / "stderr"
    with stdout.open("wb") as out, stderr.open("wb") as err:
        try:
            proc = subprocess.run([python, "-I", "-B", str(TARGET)], cwd=root, env=env, preexec_fn=child_limits,
                                  timeout=WALL_SECONDS, stdout=out, stderr=err, stdin=subprocess.DEVNULL)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = "TIMEOUT"
    if code == 0:
        try:
            result = json.loads(stdout.read_bytes())
            if isinstance(result, dict) and result.get("numpy_version") == "2.5.5" and result.get("status") in {"PASS", "FAIL"}:
                return result
        except (ValueError, UnicodeError):
            pass
        code = "INVALID_RECEIPT"
    tail = stderr.read_bytes()[-4096:].decode("utf-8", errors="replace")
    return {"status": "FAIL", "exit": code, "stderr_tail": tail.replace(str(root), "<trial>").replace(str(ROOT), "<checkout>")}


def run(wheel_dir=None):
    if hashlib.sha256(PROVENANCE.read_bytes()).hexdigest() != PROOF_DIGEST:
        raise ValueError("publisher bundle digest mismatch")
    identity = source_identity()
    target = verify_runtime(observed_runtime(), load("runtime.json"))
    libc, release = platform.libc_ver()
    if sys.platform != "linux" or libc != "glibc" or tuple(map(int, release.split(".")[:2])) < (2, 27):
        raise ValueError("requires standard CPython on Linux x86_64 glibc 2.27 or later")
    with tempfile.TemporaryDirectory(prefix="asc-f1-") as temp:
        root = Path(temp)
        wheel = root / NAME
        if wheel_dir:
            with (wheel_dir / NAME).open("rb") as source, wheel.open("wb") as dest:
                dest.write(source.read(SIZE + 1))
        else:
            with urlopen(SOURCE, timeout=60) as source, wheel.open("wb") as dest:
                dest.write(source.read(SIZE + 1))
        artifact = inspect_wheel(wheel)
        venv = root / "venv"
        env = {"PATH": os.defpath, "HOME": str(root), "TMPDIR": str(root), "LC_ALL": "C",
               "OPENBLAS_NUM_THREADS": "1", "OPENBLAS_DEFAULT_NUM_THREADS": "1", "OMP_NUM_THREADS": "1",
               "GOTO_NUM_THREADS": "1", "PIP_CONFIG_FILE": os.devnull}
        libdir = sysconfig.get_config_var("LIBDIR")
        libpython = sysconfig.get_config_var("LDLIBRARY")
        if libdir and libpython and Path(libdir).is_absolute() and (Path(libdir) / libpython).is_file():
            env["LD_LIBRARY_PATH"] = libdir
        subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], check=True, env=env, cwd=root, timeout=90)
        python = str(venv / "bin/python")
        pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
        subprocess.run([*pip, "install", "--quiet", "--no-index", "--no-deps", "--only-binary=:all:",
                        "--require-hashes", "--find-links", str(root), "-r", str(LOCK)],
                       check=True, env=env, cwd=root, timeout=90)
        subprocess.run([*pip, "check"], check=True, stdout=subprocess.DEVNULL, env=env, cwd=root, timeout=30)
        start = perf_counter_ns()
        result = run_native(python, root, env)
        elapsed = perf_counter_ns()-start
        return {"schema": "ASC-NUMERICAL-F1-RECEIPT-1", "runtime": target, "glibc": release, "artifact": artifact,
                "source": identity, "publisher_bundle_sha256": PROOF_DIGEST,
                "limits": {"cpu_seconds": CPU_SECONDS, "address_space_bytes": MEMORY_BYTES, "wall_seconds": WALL_SECONDS,
                           "regular_file_bytes": MAX_OUTPUT_BYTES, "blas_threads_requested": 1},
                "native_process_wall_ns": elapsed, "trial": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel-dir", type=Path, help="Use the exact cached wheel for fully offline replay.")
    parser.add_argument("--output", type=Path, help="Write the JSON receipt here; default is stdout.")
    args = parser.parse_args()
    try:
        result = run(args.wheel_dir)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        result = {"schema": "ASC-NUMERICAL-F1-RECEIPT-1", "trial": {"status": "FAIL", "stage": "SETUP",
                  "exception": type(exc).__name__, "message": str(exc)[:512]}}
    data = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(data, encoding="utf-8")
    else:
        print(data, end="")
    return 0 if result["trial"]["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
