"""Developer-only supervised exact arithmetic. No public entry point or registry."""
import errno
import fractions
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import selectors
import signal
import struct
import subprocess
import sys
import sysconfig
import time
import threading

from .contracts import decode_request, fields, require, unique_object, validate_exact
from .registry import DIMENSIONS
from .resources import _plan_validated

CHILD = Path(__file__).with_name("dev_worker_child.py").resolve()
LAUNCHER = "/usr/bin/prlimit"
PROBES = ("timeout", "memory", "flood", "io", "descendant", "environment")


_BASE_SOURCES = ("asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py",
                 "asc/dev_worker_child.py", "asc/dev_worker.py", "asc/evidence.py",
                 "asc/registry.py", "asc/resources.py", "state/resource_policy.json", ".python-version")


def _digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def measure_identity(*, local_math=False, scalar_chain=False):
    """Hash the fixed local source closure, Python runtime, arithmetic modules and launcher."""
    root = CHILD.parents[1]
    sources = _BASE_SOURCES
    if local_math:
        sources += ("asc/local_kernel.py", "asc/dev_matrix.py", "asc/dev_matrix_check.py",
                    "asc/dev_polynomial.py", "asc/dev_definite_integral.py", "state/local_capabilities.json")
    if scalar_chain:
        sources += ("asc/dev_scalar_chain.py",)
    stdlib = {}
    for module in (math, fractions):
        path = getattr(module, "__file__", None)
        stdlib[module.__name__] = _digest(path) if path else "BUILT_IN"
    # Some distributions put CPython in a shared library behind a small executable.
    libraries = {}
    with open("/proc/self/maps", encoding="utf-8") as maps:
        for line in maps:
            parts = line.rstrip().split(maxsplit=5)
            if len(parts) == 6 and parts[5].startswith("/"):
                name = Path(parts[5]).name
                if name.startswith("libpython") and name not in libraries:
                    libraries[name] = _digest(parts[5])
    return {
        "python_version": sys.version.split()[0], "python_build": sys.version,
        "python_sha256": _digest("/proc/self/exe"), "kernel_release": os.uname().release,
        "launcher_sha256": _digest(LAUNCHER), "dependencies": ["Python standard library"],
        "stdlib": stdlib, "libpython": libraries, "sources": {p: _digest(root / p) for p in sources},
    }


def _validate_ready(hello, memory, *, local_math=False, scalar_chain=False):
    fields(hello, {"ready", "controls", "identity"})
    expected = {"memory_bytes": memory, "parent_death_signal": "SIGKILL", "no_new_privs": True,
                "seccomp": "x86_64-allowlist-v1", "process_creation": "DENIED",
                "filesystem": "DENIED", "network": "DENIED", "environment_keys": []}
    require(hello["ready"] is True and hello["controls"] == expected
            and hello["controls"]["no_new_privs"] is True
            and type(hello["controls"]["memory_bytes"]) is int, "Invalid worker control handshake")
    require(hello["identity"] == measure_identity(local_math=local_math, scalar_chain=scalar_chain), "Worker identity mismatch")


def _validate_reply(reply, digest, kind):
    fields(reply, {"request_sha256", "output", "code", "observations"})
    require(reply["request_sha256"] == digest, "Worker input mismatch")
    code = reply["code"]
    if kind == "scalar_chain":
        require(code in (None, "INVALID_OPERATION", "OUTPUT_LIMIT_EXCEEDED", "MEMORY_LIMIT")
                and ((reply["output"] is None) == (code is not None)), "Invalid composition outcome")
        if code == "MEMORY_LIMIT":
            require(reply["observations"] == {}, "Unverified memory-limit trace")
        else:
            fields(reply["observations"], {"steps"})
    elif kind in ("arithmetic", "local_math"):
        require(code in (None, "INVALID_OPERATION", "OUTPUT_LIMIT_EXCEEDED", "MEMORY_LIMIT")
                and ((reply["output"] is None) == (code is not None))
                and reply["observations"] == {}, "Invalid arithmetic reply")
    else:
        expected = {
            "io": (None, {"filesystem_errno": errno.EPERM, "network_errno": errno.EPERM}),
            "descendant": (None, {"fork_errno": errno.EPERM}),
            "environment": (None, {"keys": []}),
            "memory": ("MEMORY_LIMIT", {"allocation_denied": True}),
        }
        # Equality of serialized JSON also distinguishes booleans and integers.
        require(reply["output"] is None and kind in expected and
                json.dumps([code, reply["observations"]], sort_keys=True) ==
                json.dumps(expected[kind], sort_keys=True), "Invalid control probe reply")


def _pair(scalar):
    if scalar["type"] == "integer":
        return int(scalar["value"]), 1
    return int(scalar["numerator"]), int(scalar["denominator"])


def _check_math(request, output):
    """Verify a canonical scalar independently by integer equality or Euclid."""
    validate_exact(output)
    arguments = request["arguments"]
    if set(arguments) != {"a", "b"} or request["capability_revision"] != "1":
        return False
    a, b = _pair(arguments["a"])
    c, d = _pair(arguments["b"])
    p, q = _pair(output)
    operation = request["capability_id"]
    if operation == "math.integer.gcd":
        if any(scalar["type"] != "integer" for scalar in (*arguments.values(), output)):
            return False
        x, y = abs(a), abs(c)
        while y:
            x, y = y, x % y
        return p == x
    if output["type"] != "rational":
        return False
    if operation == "math.rational.add":
        return p * b * d == (a * d + b * c) * q
    if operation == "math.rational.multiply":
        return p * b * d == a * c * q
    if operation == "math.rational.divide":
        return c != 0 and p * b * c == a * d * q
    return False


def _exchange(proc, payload, deadline, ceiling, cancel, usage, started=None, memory_bytes=None, *, chain_clock=None):
    """Bound both output pipes together. Kill before reaping on every failure."""
    stdout = bytearray()
    with selectors.DefaultSelector() as channels:
        for pipe, event in ((proc.stdin, selectors.EVENT_WRITE),
                            (proc.stdout, selectors.EVENT_READ),
                            (proc.stderr, selectors.EVENT_READ)):
            os.set_blocking(pipe.fileno(), False)
            if pipe is not proc.stdin or chain_clock is None:
                channels.register(pipe, event)
        pending = memoryview(payload)
        while channels.get_map():
            if cancel is not None and cancel.is_set():
                return stdout, "CANCELLED"
            remaining = (deadline - time.monotonic_ns()) / 1e9
            if remaining <= 0:
                return stdout, "DEADLINE_EXCEEDED"
            for key, _ in channels.select(min(remaining, 0.025)):
                pipe = key.fileobj
                if pipe is proc.stdin:
                    try:
                        pending = pending[os.write(pipe.fileno(), pending[:4096]):]
                    except BrokenPipeError:
                        pending = b""
                    if pending:
                        continue
                else:
                    total = usage["stdout_bytes"] + usage["stderr_bytes"]
                    chunk = os.read(pipe.fileno(), min(8192, ceiling + 1 - total))
                    if chunk:
                        name = "stdout_bytes" if pipe is proc.stdout else "stderr_bytes"
                        usage[name] += len(chunk)
                        if pipe is proc.stdout:
                            stdout.extend(chunk[:ceiling - len(stdout)])
                        if total + len(chunk) > ceiling:
                            return stdout, "OUTPUT_LIMIT_EXCEEDED"
                        if chain_clock is not None and "ready" not in chain_clock and b"\n" in stdout:
                            # A composition receives its only input after the real OS
                            # handshake. No other worker protocol changes its timing.
                            try:
                                hello = json.loads(stdout.partition(b"\n")[0], object_pairs_hook=unique_object)
                                _validate_ready(hello, memory_bytes, scalar_chain=True)
                            except (KeyError, OSError, TypeError, ValueError, RecursionError):
                                return stdout, "INVALID_WORKER_RECORD"
                            chain_clock["ready"] = time.monotonic_ns()
                            channels.register(proc.stdin, selectors.EVENT_WRITE)
                        if started is not None and stdout.count(b"\n") >= 2:
                            # The normal ready frame precedes the fixed probe's acknowledgement.
                            first, frame, _ = stdout.split(b"\n", 2)
                            try:
                                hello = json.loads(first, object_pairs_hook=unique_object)
                                _validate_ready(hello, memory_bytes)
                                ack = json.loads(frame, object_pairs_hook=unique_object)
                            except (KeyError, OSError, TypeError, ValueError, RecursionError):
                                return stdout, "INVALID_WORKER_RECORD"
                            if ack != {"probe_started": "timeout", "request_sha256": hashlib.sha256(payload).hexdigest()}:
                                return stdout, "INVALID_WORKER_RECORD"
                            if time.monotonic_ns() >= deadline:
                                return stdout, "DEADLINE_EXCEEDED"
                            started.set()
                            started = None
                        continue
                channels.unregister(pipe)
                pipe.close()
    # EOF does not imply exit. Reap only after the worker has really exited,
    # and leave the PID reserved for process-group termination until then.
    while True:
        if cancel is not None and cancel.is_set():
            return stdout, "CANCELLED"
        if time.monotonic_ns() >= deadline:
            return stdout, "DEADLINE_EXCEEDED"
        info = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG)
        if info is not None:
            return stdout, None
        time.sleep(0.001)


def _collect(proc, usage):
    """Terminate the private process group and obtain rusage for this PID alone."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    _, status, measured = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    usage.update(exit_code=proc.returncode, peak_rss_bytes=measured.ru_maxrss * 1024,
                 user_cpu_s=measured.ru_utime, system_cpu_s=measured.ru_stime)
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        pipe.close()


def _read_fd(syscall):
    """Extract only read(2)'s descriptor from the x86-64 procfs snapshot."""
    words = syscall.split(maxsplit=2)
    if len(words) < 2 or words[0] != "0" or len(words[1]) > 18:
        return None
    try:
        fd = int(words[1], 0)
    except ValueError:
        return None
    return fd if 3 <= fd <= 0x7fffffff else None


def _read_target_label(directory, fd):
    """Match only known public files; never open the file behind the procfs link."""
    try:
        target = os.readlink(directory / "fd" / str(fd))
        if target == os.readlink("/proc/self/exe"):
            return "CPYTHON_EXECUTABLE"
    except OSError:
        return "UNKNOWN"
    if target == LAUNCHER:
        return "RESOURCE_LAUNCHER"
    for module in (math, fractions):
        if target == getattr(module, "__file__", None):
            return "STDLIB_" + module.__name__.upper()
    libdir = sysconfig.get_config_var("LIBDIR")
    if libdir:
        for key in ("LDLIBRARY", "INSTSONAME"):
            lib = sysconfig.get_config_var(key)
            if lib and lib.startswith("libpython") and os.path.basename(lib) == lib and target == os.path.join(libdir, lib):
                return "CPYTHON_SHARED_LIBRARY"
    for name in _BASE_SOURCES:
        if target == str(CHILD.parents[1] / name):
            return "SOURCE_" + name.lstrip(".").upper().replace(".", "_").replace("/", "_").replace("-", "_")
    return "UNKNOWN"


def _bootstrap_readback(pid):
    """Snapshot the unreaped fixed diagnostic child, exporting no paths or syscall arguments."""
    directory = Path("/proc") / str(pid)

    def read(name):
        try:
            with (directory / name).open("rb") as stream:
                return stream.read(16384).decode("ascii", errors="replace")
        except OSError:
            return ""

    values = {}
    for name in ("status", "io"):
        for line in read(name).splitlines():
            key, _, value = line.partition(":")
            if key in ("Threads", "NoNewPrivs", "Seccomp", "Seccomp_filters", "rchar", "wchar", "syscr", "syscw"):
                if value.strip().isascii() and value.strip().isdecimal():
                    values[key] = int(value.strip())
            elif key == "State" and value.split() and value.split()[0] in ("R", "S", "D", "T", "t", "Z", "X", "I"):
                values["State"] = value.split()[0]
    syscall = read("syscall")
    call = syscall.split(maxsplit=1)
    if call and (call[0] == "-1" or call[0].isascii() and call[0].isdecimal()):
        values["syscall_number"] = int(call[0])
        if values["syscall_number"] == 0:
            values["read_target"] = "UNKNOWN"
            fd = _read_fd(syscall)
            if fd is not None:
                label = _read_target_label(directory, fd)
                if label != "UNKNOWN" and _read_fd(read("syscall")) == fd:
                    values["read_target"] = label
    wait = read("wchan").strip()
    for label in ("pipe", "futex", "nanosleep", "ep_poll", "filemap", "page", "wait", "schedule"):
        if label in wait:
            values["wait_class"] = label
            break
    return values


def _run(kind, payload, cancel, started=None, on_launch=None):
    local_math = kind == "local_math"
    if local_math:
        from .local_kernel import decode_local, verify
        request = decode_local(payload)
    elif kind == "scalar_chain":
        from .dev_scalar_chain import decode, verify_chain
        request = decode(payload)
    else:
        request = decode_request(payload)
    limits = _plan_validated(request)["effective_limits"]
    usage = {"worker_pid": None, "exit_code": None, "wall_ns": None, "peak_rss_bytes": None,
             "stdout_bytes": 0, "stderr_bytes": 0, "user_cpu_s": None, "system_cpu_s": None}
    record = {
        "schema_version": "ASC-DEV-WORKER-1", "scope": "TRUSTED_DEVELOPMENT",
        "kind": {"arithmetic": "ARITHMETIC", "local_math": "LOCAL_MATH", "scalar_chain": "SCALAR_CHAIN_TRIAL"}.get(kind, "CONTROL_PROBE"),
        "probe": kind if kind in PROBES else None,
        "request_id": request["request_id"], "request_sha256": hashlib.sha256(payload).hexdigest(),
        "worker_request_sha256": None,
        "capability_id": request["capability_id"], "capability_revision": request["capability_revision"],
        "limits": limits, "usage": usage, "controls": {}, "identity": {}, "output": None,
        "observations": {}, "checks": dict.fromkeys(DIMENSIONS, "NOT_RUN"),
        "status": "UNAVAILABLE", "code": "CONTROL_UNAVAILABLE",
    }
    if (sys.platform != "linux" or platform.machine().lower() != "x86_64"
            or struct.calcsize("P") != 8):
        record["code"] = "UNSUPPORTED_PLATFORM"
        return record
    pin = (CHILD.parents[1] / ".python-version").read_text(encoding="ascii").strip()
    if (platform.python_implementation() != "CPython" or platform.python_version() != pin
            or sysconfig.get_config_var("Py_GIL_DISABLED") not in (None, 0, "0", "", False)
            or sys.version_info.releaselevel != "final"):
        record["code"] = "UNSUPPORTED_RUNTIME"
        return record
    if cancel is not None and cancel.is_set():
        record.update(status="CANCELLED", code="CANCELLED")
        return record
    # Even the executable's first page cannot be mapped under this RLIMIT_AS.
    if limits["memory_bytes"] < os.sysconf("SC_PAGE_SIZE"):
        return record
    start = time.monotonic_ns()
    deadline = start + 1_000_000 * limits["wall_time_ms"]
    memory = str(limits["memory_bytes"])
    command = [LAUNCHER, "--as=" + memory, "--core=0", "--", sys.executable,
               "-I", "-S", "-B", str(CHILD), kind, memory, str(os.getpid())]
    # Hosted CPython builds can require their own libpython directory at startup.
    # Derive this one loader setting from the trusted interpreter installation.
    boot_env = {}
    if sysconfig.get_config_var("Py_ENABLE_SHARED"):
        boot_env["LD_LIBRARY_PATH"] = str(Path(sys.base_prefix) / "lib")
    try:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, cwd="/", env=boot_env, bufsize=0,
                                close_fds=True, start_new_session=True)
    except OSError:
        usage["wall_ns"] = time.monotonic_ns() - start
        return record
    usage["worker_pid"] = proc.pid
    chain_clock = {} if kind == "scalar_chain" else None
    try:
        if on_launch is not None:
            on_launch(proc.pid)
        kwargs = {"chain_clock": chain_clock} if chain_clock is not None else {}
        stdout, failure = _exchange(proc, payload, deadline, limits["result_bytes"], cancel, usage,
                                    started, limits["memory_bytes"], **kwargs)
        if started is not None and failure == "DEADLINE_EXCEEDED" and not usage["stdout_bytes"]:
            usage["pre_ready_readback"] = _bootstrap_readback(proc.pid)
    finally:
        before_reap = time.monotonic_ns()
        _collect(proc, usage)
        reaped = time.monotonic_ns()
        usage["wall_ns"] = reaped - start
        if chain_clock is not None:
            ready = chain_clock.get("ready")
            record["worker_phases_ns"] = {"launch_to_verified_ready": ready - start if ready is not None else None,
                                          "ready_to_exchange_end": before_reap - ready if ready is not None else None,
                                          "reap_and_close": reaped - before_reap}

    first, separator, remainder = stdout.partition(b"\n")
    try:
        if separator:
            hello = json.loads(first, object_pairs_hook=unique_object)
            _validate_ready(hello, limits["memory_bytes"], local_math=local_math, scalar_chain=kind == "scalar_chain")
            record.update(identity=hello["identity"], controls=hello["controls"])
        if failure:
            record.update(status="CANCELLED" if failure == "CANCELLED" else "ERROR", code=failure)
        elif record["controls"] and proc.returncode == 0 and usage["stderr_bytes"] == 0:
            received = json.loads(remainder, object_pairs_hook=unique_object)
            _validate_reply(received, record["request_sha256"], kind)
            code = received["code"]
            if kind == "scalar_chain" and code != "MEMORY_LIMIT":
                verify_chain(payload, received["output"], code, received["observations"])
            record["worker_request_sha256"] = received["request_sha256"]
            if code is not None:
                record.update(status="ERROR", code=code, observations=received["observations"])
            elif kind == "scalar_chain":
                record.update(status="SUCCESS", code=None, output=received["output"], observations=received["observations"])
                record["checks"] = dict.fromkeys(DIMENSIONS, "NOT_APPLICABLE")
                record["checks"]["mathematical"] = "PASS"
            elif kind in ("arithmetic", "local_math"):
                check = verify if local_math else _check_math
                passed = check(request, received["output"])
                record["checks"] = dict.fromkeys(DIMENSIONS, "NOT_APPLICABLE")
                record["checks"]["mathematical"] = "PASS" if passed else "FAIL"
                if passed:
                    record.update(status="SUCCESS", code=None, output=received["output"])
                else:
                    record.update(status="ERROR", code="VERIFICATION_FAILED")
            else:
                record.update(status="SUCCESS", code=None, observations=received["observations"])
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        record.update(status="ERROR", code="INVALID_WORKER_RECORD", output=None)
    if len(json.dumps(record, ensure_ascii=True).encode("ascii")) > limits["result_bytes"]:
        record.update(status="ERROR", code="OUTPUT_LIMIT_EXCEEDED", identity={}, output=None,
                      observations={}, checks=dict.fromkeys(DIMENSIONS, "NOT_RUN"))
    return record


def run_trusted(payload, *, cancel=None):
    """Execute one trusted synthetic exact request; return a measured developer record.

    Input is v0.1 UTF-8 request bytes. An optional local threading.Event cancels work.
    Malformed wire data raises ContractError. Unsupported controls deny execution.
    """
    return _run("arithmetic", payload, cancel)


def run_probe(kind, payload, *, cancel=None, started=None, on_launch=None):
    """Exercise one fixed local workload. An optional fresh timeout-probe Event
    is set after the confined child acknowledges the exact input and enters the wait.
    """
    require(type(kind) is str and kind in PROBES, "Unknown developer control probe")
    require(started is None or (kind == "timeout" and isinstance(started, threading.Event)
                                and not started.is_set()), "A timeout start signal must be a new Event")
    require(on_launch is None or (kind == "timeout" and callable(on_launch)),
            "Only the fixed timeout probe accepts a parent launch observer")
    return _run(kind, payload, cancel, started, on_launch)
