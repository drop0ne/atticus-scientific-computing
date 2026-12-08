"""Measure fixed Linux interpreter, runtime-file and scientific-import phases on a trusted host."""
from time import monotonic_ns

ENTRY_NS = monotonic_ns()

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import sysconfig
import tempfile
from time import process_time_ns

ROOT = Path(__file__).resolve().parents[1]
THREAD_ENV = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
LIMITS = {"wall_seconds": 25, "cpu_seconds": 10, "address_space_bytes": 512 << 20, "file_bytes": 65536}
PINS = {"python": "3.14.10", "numpy": "2.5.5", "scipy": "1.18.1"}
SOURCES = ("tools/measure_runtime_startup.py", "tools/run_scalar_chain_comparison.py",
           "asc/dev_worker.py", "asc/dev_worker_child.py", "asc/dev_scalar_chain.py",
           "asc/dev_arithmetic.py", "tools/run_worker_examples.py", ".python-version")


def counters():
    """Sample current thread scheduler wait and process CPU, faults, logical and block I/O."""
    import resource
    usage = resource.getrusage(resource.RUSAGE_SELF)
    values = dict(minor_faults=usage.ru_minflt, major_faults=usage.ru_majflt,
                  voluntary_switches=usage.ru_nvcsw, involuntary_switches=usage.ru_nivcsw)
    try:
        for line in Path("/proc/self/io").read_text().splitlines():
            key, value = line.split(":")
            if key in {"rchar", "read_bytes"}:
                values[key] = int(value)
    except (OSError, ValueError):
        pass
    try:
        fields = Path("/proc/thread-self/schedstat").read_text().split()
        values["runqueue_ns"] = int(fields[1])
    except (OSError, ValueError, IndexError):
        pass
    values.update(wall_ns=monotonic_ns(), cpu_ns=process_time_ns())
    return values


def measure(action):
    before = counters()
    result = action()
    after = counters()
    return result, {key: after[key] - before[key] for key in before.keys() & after.keys()}


def hash_runtime_file(path):
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if not 0 < size <= 256 << 20:
            raise ValueError("runtime file outside diagnostic bounds")
        return {"bytes": size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def runtime_child():
    """Use one new interpreter; report paths by fixed roles, never by local directory."""
    import resource
    started = monotonic_ns()
    if platform.python_version() != PINS["python"] or sys.implementation.name != "cpython" or sysconfig.get_config_var("Py_GIL_DISABLED"):
        raise ValueError("requires pinned standard-GIL CPython")
    if any(name in sys.modules for name in ("numpy", "scipy", "scipy.integrate")):
        raise ValueError("scientific modules must not be preloaded")
    mapped = {}
    for line in Path("/proc/self/maps").read_text().splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) == 6 and parts[-1].startswith("/") and Path(parts[-1]).name.startswith("libpython"):
            mapped[Path(parts[-1]).name] = Path(parts[-1])
    paths = [("executable", Path("/proc/self/exe"))]
    if mapped:
        paths.extend(("mapped_libpython", value) for value in mapped.values())
    else:
        configured = Path(sysconfig.get_config_var("LIBDIR")) / sysconfig.get_config_var("LDLIBRARY")
        if configured.is_file():
            paths.append(("unmapped_installed_libpython", configured))
    stages = {}
    artifacts = []
    for i, (role, path) in enumerate(paths):
        value, stages[f"hash_{i}"] = measure(lambda: hash_runtime_file(path))
        artifacts.append({"role": role, **value})
    import importlib
    numpy, stages["import_numpy"] = measure(lambda: importlib.import_module("numpy"))
    scipy, stages["import_scipy"] = measure(lambda: importlib.import_module("scipy"))
    _, stages["import_scipy_integrate"] = measure(lambda: importlib.import_module("scipy.integrate"))
    if numpy.__version__ != PINS["numpy"] or scipy.__version__ != PINS["scipy"]:
        raise ValueError("scientific package versions differ from trial pins")
    from ctypes import CDLL, c_int
    libraries = set()
    for line in Path("/proc/self/maps").read_text().splitlines():
        parts = line.split(maxsplit=5)
        if len(parts) == 6 and parts[-1].startswith("/") and "openblas" in Path(parts[-1]).name.lower():
            libraries.add(Path(parts[-1]))
    blas = {}
    for lib in sorted(libraries):
        handle = CDLL(str(lib))
        for symbol in ("scipy_openblas_get_num_threads64_", "scipy_openblas_get_num_threads",
                       "openblas_get_num_threads64_", "openblas_get_num_threads"):
            found = getattr(handle, symbol, None)
            if found is not None:
                found.restype = c_int
                found.argtypes = []
                blas[lib.name] = found()
                break
        else:
            blas[lib.name] = "UNKNOWN"
    return {"entry_ns": ENTRY_NS, "script_import_ns": started - ENTRY_NS,
            "files": artifacts, "stages": stages, "package_versions": PINS,
            "threads_after_imports": len(os.listdir("/proc/self/task")),
            "loaded_blas_threads": blas, "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "exit_marker_ns": monotonic_ns()}


def native_sample():
    """Launch only the fixed diagnostic under the inherited hard resource ceilings."""
    env = dict(THREAD_ENV)
    libdir = sysconfig.get_config_var("LIBDIR")
    if libdir:
        env["LD_LIBRARY_PATH"] = libdir
    command = ["/usr/bin/prlimit", f"--as={LIMITS['address_space_bytes']}",
               f"--cpu={LIMITS['cpu_seconds']}", f"--fsize={LIMITS['file_bytes']}",
               "--core=0", "--", sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child"]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = monotonic_ns()
        try:
            proc = subprocess.run(command, env=env, cwd="/", stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=err, timeout=LIMITS["wall_seconds"])
        except subprocess.TimeoutExpired:
            return {"status": "DEADLINE_EXCEEDED", "wall_ns": monotonic_ns() - start}
        end = monotonic_ns()
        if proc.returncode != 0 or err.tell() or out.tell() >= LIMITS["file_bytes"]:
            return {"status": "CHILD_FAILURE", "exit_code": proc.returncode, "stdout_bytes": out.tell(),
                    "stderr_bytes": err.tell(), "wall_ns": end - start}
        out.seek(0)
        row = json.load(out)
    entry = row.pop("entry_ns")
    exit_marker = row.pop("exit_marker_ns")
    if not start <= entry <= exit_marker <= end:
        raise ValueError("inconsistent Linux monotonic samples")
    return {"status": "MEASURED", **row, "launch_to_script_ns": entry - start,
            "serialize_to_reap_ns": end - exit_marker, "wall_ns": end - start}


def exact_sample(index):
    """Use the original fixed four-operation worker, its independent verifier and cleanup observation."""
    from tools.run_scalar_chain_comparison import fused
    from tools.run_worker_examples import cleanup_observations
    sample = fused("scalar_chain", index)
    row = sample["receipt"]
    usage = row["usage"]
    cleanup = cleanup_observations(usage["worker_pid"])
    return {"sample": sample, "cleanup": cleanup}


def run():
    """Three fresh pinned native launches and three supervised exact controls in alternating order."""
    import shutil
    sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
    distribution = platform.freedesktop_os_release()
    virt = shutil.which("systemd-detect-virt")
    kind = "UNKNOWN"
    if virt:
        found = subprocess.run([virt, "--container"], capture_output=True, text=True, timeout=3)
        if found.returncode == 0:
            kind = found.stdout.strip()
        elif found.returncode == 1:
            kind = "NO_CONTAINER_DETECTED"
    samples = []
    for i in range(3):
        if i % 2:
            normal = native_sample()
            exact = exact_sample(i + 1)
        else:
            exact = exact_sample(i + 1)
            normal = native_sample()
        match = False
        if normal["status"] == "MEASURED":
            exe = next(f for f in normal["files"] if f["role"] == "executable")
            libs = {f["sha256"] for f in normal["files"] if f["role"] == "mapped_libpython"}
            identity = exact["sample"]["receipt"]["identity"]
            match = exe["sha256"] == identity.get("python_sha256") and libs == set(identity.get("libpython", {}).values())
        samples.append({"repeat": i + 1, "exact_first": i % 2 == 0, "native": normal, "exact": exact,
                        "measured_runtime_matches_exact_worker": match})
    result = all(row["measured_runtime_matches_exact_worker"] and row["exact"]["sample"]["verified"] and all(row["exact"]["cleanup"].values())
                 and row["native"]["threads_after_imports"] == 1 and row["native"]["loaded_blas_threads"]
                 and all(n == 1 for n in row["native"]["loaded_blas_threads"].values()) for row in samples)
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    return {"schema": "ASC-RUNTIME-STARTUP-1", "status": "PASS" if result else "FAIL",
            "checkout_revision": git("rev-parse", "HEAD"), "source_paths_clean": not git("status", "--porcelain", "--", *SOURCES),
            "source_sha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in SOURCES},
            "distribution": distribution.get("DEBIAN_VERSION_FULL", distribution.get("VERSION_ID")),
            "distribution_id": distribution.get("ID"), "kernel": platform.release(), "architecture": platform.machine(),
            "libc": list(platform.libc_ver()), "runtime": platform.python_version(), "container_detection": kind,
            "local_kvm_device": Path("/dev/kvm").exists(), "local_libvirt_socket": Path("/run/libvirt/libvirt-sock").exists(),
            "native_probe_limits": LIMITS, "requested_thread_environment": THREAD_ENV, "samples": samples,
            "cache_state": "UNKNOWN", "delay_cause": "UNKNOWN", "execution_authenticity": "UNKNOWN", "ordinary_dispatch": False}


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _positive(value):
    return type(value) is int and value > 0


def verify_native_sample(normal, identity):
    """Check measured file identities, import threads, memory and monotonic durations for one process."""
    _check(normal["status"] == "MEASURED" and normal["package_versions"] == PINS and
          normal["threads_after_imports"] == 1 and normal["loaded_blas_threads"] and
          all(type(n) is int and n == 1 for n in normal["loaded_blas_threads"].values()), "native imports")
    _check(_positive(normal["peak_rss_kib"]) and normal["peak_rss_kib"] * 1024 <= LIMITS["address_space_bytes"],
          "resident memory observation")
    files = normal["files"]
    _check(1 <= len(files) <= 8 and files[0]["role"] == "executable"
          and files[0]["sha256"] == identity["python_sha256"], "runtime file identity")
    roles = [f["role"] for f in files[1:]]
    _check(all(role == "mapped_libpython" for role in roles) or roles == ["unmapped_installed_libpython"],
          "mapped versus installed runtime file")
    _check({f["sha256"] for f in files if f["role"] == "mapped_libpython"} == set(identity["libpython"].values()),
          "mapped runtime identity")
    _check(all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and _positive(f["bytes"]) and f["bytes"] <= 256 << 20
              for f in files), "hash or byte count")
    stages = normal["stages"]
    expected = {f"hash_{i}" for i in range(len(files))} | {"import_numpy", "import_scipy", "import_scipy_integrate"}
    _check(set(stages) == expected, "missing or extra timing stages")
    required = {"wall_ns", "cpu_ns", "minor_faults", "major_faults", "voluntary_switches", "involuntary_switches"}
    for stage in stages.values():
        _check(required <= set(stage) <= required | {"runqueue_ns", "rchar", "read_bytes"} and
              all(type(v) is int and v >= 0 for v in stage.values()) and _positive(stage["wall_ns"]), "stage metrics")
    for i, f in enumerate(files):
        _check(stages[f"hash_{i}"].get("rchar", f["bytes"]) >= f["bytes"], "logical bytes shorter than hashed file")
    overhead = [normal[name] for name in ("launch_to_script_ns", "script_import_ns", "serialize_to_reap_ns")]
    _check(all(_positive(v) for v in overhead) and _positive(normal["wall_ns"]) and
          sum(overhead) + sum(t["wall_ns"] for t in stages.values()) <= normal["wall_ns"],
          "inconsistent wall-time intervals")


def verify(report, *, expected_revision=None):
    """Replay source identities, exact controls, diagnostic timing bounds and observed import thread counts."""
    from tools.run_scalar_chain_comparison import CHAIN_SOURCES
    from tools.verify_scalar_chain_comparison import _single
    from tools.verify_research_reuse import _source_hashes

    _check(report["schema"] == "ASC-RUNTIME-STARTUP-1" and report["status"] == "PASS"
          and report["ordinary_dispatch"] is False and report["execution_authenticity"] == "UNKNOWN"
          and report["delay_cause"] == "UNKNOWN" and report["cache_state"] == "UNKNOWN", "diagnostic scope")
    _check(report["native_probe_limits"] == LIMITS and report["requested_thread_environment"] == THREAD_ENV
          and report["runtime"] == PINS["python"] and report["architecture"] == "x86_64", "observed profile")
    _check(re.fullmatch(r"[0-9a-f]{40}", report["checkout_revision"]) and type(report["source_paths_clean"]) is bool
          and report["source_sha256"] == _source_hashes(SOURCES), "diagnostic sources")
    if expected_revision is not None:
        _check(report["source_paths_clean"] is True and report["checkout_revision"] == expected_revision,
               "requested clean producer revision")
    _check(len(report["samples"]) == 3, "expected three trials")
    sources = _source_hashes(CHAIN_SOURCES)
    seen = set()
    first_files = report["samples"][0]["native"]["files"]
    for index, sample in enumerate(report["samples"], 1):
        _check(sample["repeat"] == index and sample["exact_first"] is (index % 2 == 1)
              and sample["measured_runtime_matches_exact_worker"] is True, "repeat or identity mismatch")
        control = sample["exact"]
        _single(control["sample"], "scalar_chain", index, report["kernel"], sources, seen)
        _check(control["cleanup"] == {"process_group_absent": True, "worker_reaped": True}, "cleanup observation")
        identity = control["sample"]["receipt"]["identity"]
        normal = sample["native"]
        _check(normal["files"] == first_files, "runtime file identities changed between trials")
        verify_native_sample(normal, identity)
    return {"status": "VERIFIED", "fresh_native_processes": 3, "exact_worker_receipts": 3,
            "execution_authenticity": "UNKNOWN", "delay_cause": "UNKNOWN", "ordinary_dispatch": False}


if __name__ == "__main__":
    if sys.argv[1:] == ["--child"]:
        print(json.dumps(runtime_child(), separators=(",", ":"), allow_nan=False))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--verify", type=Path, help="replay a retained diagnostic using a matching checkout")
        group.add_argument("--output", type=Path, help="new file for the full timing record")
        parser.add_argument("--revision", help="required clean exact producer for offline verification")
        args = parser.parse_args()
        if args.revision and not args.verify:
            parser.error("--revision applies to --verify")
        if args.verify:
            sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
            from asc.contracts import unique_object
            with args.verify.open("rb") as stream:
                data = stream.read(131073)
            if len(data) > 131072:
                parser.error("startup receipt exceeds bound")
            print(json.dumps(verify(json.loads(data, object_pairs_hook=unique_object), expected_revision=args.revision), sort_keys=True))
            raise SystemExit(0)
        if sys.platform != "linux" or platform.machine() != "x86_64":
            parser.error("requires Linux x86-64")
        if args.output.exists():
            parser.error("choose a new output file")
        report = run()
        payload = (json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")
        with args.output.open("xb") as dest:
            dest.write(payload)
        print(json.dumps({"status": report["status"], "bytes": len(payload),
                          "sha256": hashlib.sha256(payload).hexdigest()}))
        raise SystemExit(report["status"] != "PASS")
