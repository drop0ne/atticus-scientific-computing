"""Child protocol and read-only Linux x86-64 policy for fixed trusted numerical fixtures."""
import ctypes as ct
import errno
import hashlib
import importlib
import json
import os
from pathlib import Path
import platform
import resource
import signal
import socket
import sys
import sysconfig
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.contracts import unique_object
from asc.dev_worker_child import Filter, Instruction, checked_prctl
from trials.layered_elliptical_operations import ELLIPTICAL_OPERATIONS, LAYERED_OPERATIONS
from trials.interface_operations import INTERFACE_OPERATIONS
from trials.r38_operations import COPULA_OPERATIONS, NONSEPARABLE_OPERATIONS
from trials.spatial_operations import PLATE_OPERATIONS
from trials.unequal_copula_operations import STUDENT_T_OPERATIONS, UNEQUAL_OPERATIONS

TARGETS = {**dict.fromkeys(LAYERED_OPERATIONS, "trials.layered_thermal"),
           **dict.fromkeys(ELLIPTICAL_OPERATIONS, "trials.elliptical_conditioning"),
           "dense": "trials.dense_scaled", "evolution": "trials.time_evolution", "sparse": "trials.sparse_stencil",
           "heat": "trials.heat_rod", "asymmetric": "trials.asymmetric_rod",
           **dict.fromkeys(PLATE_OPERATIONS, "trials.heat_plate"),
           **dict.fromkeys(INTERFACE_OPERATIONS, "trials.thermal_interface"),
           **dict.fromkeys(NONSEPARABLE_OPERATIONS, "trials.nonseparable_heat"),
           **dict.fromkeys(COPULA_OPERATIONS, "trials.gaussian_copula"),
           **dict.fromkeys(UNEQUAL_OPERATIONS, "trials.unequal_diffusivity"),
           **dict.fromkeys(STUDENT_T_OPERATIONS, "trials.student_t_copula"),
           "statistics": "trials.statistical_foundations", "thermal_poisson": "trials.thermal_poisson"}
SPARSE_SOLVES = {*LAYERED_OPERATIONS, "cancel_layered", "thermal_poisson", "heat", "asymmetric", "cancel_asymmetric", *PLATE_OPERATIONS, *INTERFACE_OPERATIONS,
                *NONSEPARABLE_OPERATIONS, *UNEQUAL_OPERATIONS, "cancel_interface", "cancel_unequal"}
SCIPY_ROLES = {*ELLIPTICAL_OPERATIONS, "evolution", "sparse", "cancel_evolution", *SPARSE_SOLVES, *COPULA_OPERATIONS, *STUDENT_T_OPERATIONS}
PROBES = ("traits", "memory", "cpu", "file", "stdout", "stderr", "wait", "cancel", "malformed", "unsupported", "oversized", "cancel_evolution")
MEMORY = 512 * 1024 * 1024
FILE = 65536
OUTPUT = 65536
DIAGNOSTIC = 8192
REQUEST = 512
SCHEMA = "ASC-NATIVE-FIXTURE-1"
RESULT_LIMITS = {**dict.fromkeys(LAYERED_OPERATIONS, 62000), **dict.fromkeys(ELLIPTICAL_OPERATIONS, 60000),
                 **dict.fromkeys(UNEQUAL_OPERATIONS, 62000),
                 **dict.fromkeys(STUDENT_T_OPERATIONS, 60000)}


def canonical(value):
    """Return a deterministic, finite, ASCII JSON encoding used for both SHA-256 bindings."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def decode(data):
    def invalid(_):
        raise ValueError("NONFINITE")
    return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid)


def emit(frame):
    sys.stdout.buffer.write(canonical(frame) + b"\n")
    sys.stdout.buffer.flush()


def filter_native(libc):
    """Install a distinct x86-64 allowlist permitting read-only imports, numerics and fixed pipes."""
    ld, eq, ret = 0x20, 0x15, 0x06
    allow = 0x7fff0000
    deny = 0x00050000 | errno.EPERM
    code = [Instruction(ld, 0, 0, 4), Instruction(eq, 1, 0, 0xc000003e),
            Instruction(ret, 0, 0, 0x80000000), Instruction(ld, 0, 0, 0)]
    # arch/x86/entry/syscalls/syscall_64.tbl. No mount, networking, thread,
    # process creation, execution, pathname mutation or asynchronous I/O setup.
    numbers = (0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16,
               17, 19, 20, 21, 24, 25, 28, 35, 39, 60, 63, 72, 79,
               89, 96, 97, 98, 99, 100, 102, 104, 107, 108, 110, 186,
               202, 204, 217, 218, 228, 229, 230, 231, 262, 267, 269,
               273, 302, 318, 332, 334, 439)
    for number in numbers:
        code.extend([Instruction(eq, 0, 1, number), Instruction(ret, 0, 0, allow)])
    # openat(dirfd, path, flags, ...). Reject writes and creation, including
    # the __O_TMPFILE bit without rejecting ordinary O_DIRECTORY traversal.
    dangerous = os.O_ACCMODE | os.O_CREAT | os.O_TRUNC | (os.O_TMPFILE & ~os.O_DIRECTORY)
    code.extend([Instruction(eq, 0, 4, 257), Instruction(ld, 0, 0, 32),
                 Instruction(0x45, 1, 0, dangerous), Instruction(ret, 0, 0, allow),
                 Instruction(ret, 0, 0, deny), Instruction(ret, 0, 0, deny)])
    table = (Instruction * len(code))(*code)
    program = Filter(len(code), table)
    checked_prctl(libc, 38, 1)
    if libc.prctl(39, 0, 0, 0, 0) != 1 or libc.prctl(22, 2, ct.byref(program), 0, 0) != 0:
        raise RuntimeError("NATIVE_FILTER")


def observe_controls():
    """Probe only the empty trial directory and unconnected sockets. No traffic is sent."""
    def observed(action):
        try:
            action()
        except OSError as exc:
            return exc.errno
        return 0

    def create_file():
        fd = os.open("forbidden-create", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)

    def fork():
        child = os.fork()
        if child == 0:
            os._exit(91)
        os.waitpid(child, 0)

    read = Path("read-canary").read_bytes() == b"ASC PUBLIC SYNTHETIC\n"
    fields = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in {"Threads", "Seccomp", "NoNewPrivs"}:
            fields[key] = int(value)
    return {"read_canary": read, "create_errno": observed(create_file),
            "ipv4_socket_errno": observed(lambda: socket.socket(socket.AF_INET).close()),
            "ipv6_socket_errno": observed(lambda: socket.socket(socket.AF_INET6).close()),
            "fork_errno": observed(fork), **fields}


def blas_readers(packages):
    """Bind the thread query exported by each reviewed wheel's OpenBLAS runtime."""
    readers = {}
    for package, symbol in packages:
        location = Path(package.__file__).resolve().parents[1] / (package.__name__ + ".libs")
        entries = list(location.glob("*openblas*.so*"))
        if len(entries) != 1:
            raise RuntimeError("BLAS_IDENTITY")
        entry = entries[0]
        function = getattr(ct.CDLL(str(entry)), symbol)
        function.argtypes, function.restype = [], ct.c_int
        readers[entry.name] = function
    return readers


def fixed_probe(operation, fd):
    if operation in {"wait", "cancel"}:
        time.sleep(65)
    elif operation in ("cancel_unequal", "cancel_layered"):
        if operation == "cancel_unequal":
            from trials.unequal_diffusivity import cancel_probe
            frame = "UNEQUAL_STEP"
        else:
            from trials.layered_thermal import cancel_probe
            frame = "LAYERED_STEP"

        def acknowledge_step(observation):
            emit({"frame": frame, "observation": observation})
            time.sleep(65)  # Block inside the solver callback until supervised cancellation.

        cancel_probe(acknowledge_step)
        raise RuntimeError("unequal thermal cancellation checkpoint missed")
    elif operation in ("cancel_asymmetric", "cancel_interface"):
        if operation == "cancel_asymmetric":
            from trials.asymmetric_rod import cancel_probe
            frame = "ROD_STEP"
        else:
            from trials.thermal_interface import cancel_probe
            frame = "INTERFACE_STEP"

        def acknowledge(step, temperature):
            emit({"frame": frame, "observation": [step, float(temperature)]})
            time.sleep(65)  # The supervisor cancels at this actual post-solve checkpoint.

        cancel_probe(acknowledge)
        raise RuntimeError("thermal cancellation checkpoint missed")
    elif operation == "cancel_evolution":
        import scipy.integrate
        def rhs(time_point, state):
            derivative = -state
            if time_point == 0.0:
                emit({"frame": "RHS", "observation": [float(time_point), float(state[0]), float(derivative[0])]})
                # Synchronization for the qualification fixture, inside the real RK45 callback.
                time.sleep(65)
            return derivative
        scipy.integrate.solve_ivp(rhs, (0.0, 1.0), [1.0], method="RK45")
    elif operation == "cpu":
        while True:
            pass
    elif operation == "memory":
        try:
            bytearray(MEMORY + 1)
        except MemoryError:
            return {"allocation": "MEMORY_LIMIT"}
    elif operation == "file":
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        first = os.write(fd, b"x" * FILE)
        try:
            os.write(fd, b"y")
        except OSError as exc:
            return {"bytes": first, "overflow_errno": exc.errno, "observed_file_size": os.fstat(fd).st_size}
    elif operation in {"stdout", "stderr"}:
        size = OUTPUT if operation == "stdout" else DIAGNOSTIC
        channel = 1 if operation == "stdout" else 2
        left = size + 1
        chunk = b"x" * 8192
        while left:
            left -= os.write(channel, chunk[:min(len(chunk), left)])
        time.sleep(65)  # Await the supervisor decision after crossing the channel ceiling.
    return {"fixture": "COMPLETE"}


def child():
    start = time.monotonic_ns()
    role, parent = sys.argv[1:]
    if role not in (*TARGETS, *PROBES, "cancel_asymmetric", "cancel_interface", "cancel_unequal", "cancel_layered") or platform.machine() != "x86_64" or sys.platform != "linux":
        return 61
    libc = ct.CDLL(None, use_errno=True)
    checked_prctl(libc, 1, signal.SIGKILL)
    if os.getppid() != int(parent):
        return 62
    if sys.version_info[:3] != (3, 14, 10) or sysconfig.get_config_var("Py_GIL_DISABLED") or sys.prefix == sys.base_prefix:
        return 63
    limits = {name: list(resource.getrlimit(typ)) for name, typ in
              (("address_space", resource.RLIMIT_AS), ("cpu", resource.RLIMIT_CPU),
               ("regular_file", resource.RLIMIT_FSIZE), ("core", resource.RLIMIT_CORE))}
    load_start = time.monotonic_ns()
    import numpy as np
    versions = {"numpy": np.__version__}
    if role == "statistics" or role in (*COPULA_OPERATIONS, *STUDENT_T_OPERATIONS, *ELLIPTICAL_OPERATIONS):
        import numpy.random
    packages = [(np, "scipy_openblas_get_num_threads64_")]
    if role in SCIPY_ROLES:
        import scipy
        if role in SPARSE_SOLVES:
            import scipy.sparse.linalg
        elif role in (*COPULA_OPERATIONS, *STUDENT_T_OPERATIONS, *ELLIPTICAL_OPERATIONS):
            import scipy.special
        elif role == "sparse":
            import scipy.sparse
        else:
            import scipy.integrate
        versions["scipy"] = scipy.__version__
        packages.append((scipy, "scipy_openblas_get_num_threads"))
    if role == "cancel_layered":
        import trials.layered_thermal
    if role == "cancel_unequal":
        import trials.unequal_diffusivity  # Load the same fixed producer as the full solve.
    mod = importlib.import_module(TARGETS[role]) if role in TARGETS else None
    readers = blas_readers(packages)
    file_fd = os.open("file-limit-fixture", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600) if role == "file" else None
    init_ns = time.monotonic_ns() - load_start
    if len(os.listdir("/proc/self/task")) != 1:
        return 64
    filter_native(libc)
    controls = observe_controls()
    def threads():
        return {name: fun() for name, fun in readers.items()}
    expected = {"numpy": "2.5.5"}
    if role in SCIPY_ROLES:
        expected["scipy"] = "1.18.1"
    if (versions != expected or any(v != 1 for v in threads().values()) or not controls["read_canary"] or
            not all(controls[k] == errno.EPERM for k in ("create_errno", "ipv4_socket_errno", "ipv6_socket_errno", "fork_errno")) or
            any(controls[k] != v for k, v in (("Threads", 1), ("Seccomp", 2), ("NoNewPrivs", 1)))):
        return 65
    emit({"frame": "READY", "limits": limits, "controls": controls, "versions": versions,
          "blas_threads": threads(), "native_import_ns": init_ns, "bootstrap_ns": time.monotonic_ns()-start})
    raw = sys.stdin.buffer.read(REQUEST + 1)
    binding = digest(raw)
    try:
        req = decode(raw)
        if len(raw) > REQUEST or canonical(req) != raw or type(req) is not dict or set(req) != {"schema", "operation"}:
            raise ValueError("INVALID_REQUEST")
        if req != {"schema": SCHEMA, "operation": role}:
            raise ValueError("UNSUPPORTED_REQUEST")
    except (ValueError, TypeError, UnicodeError) as exc:
        code = "UNSUPPORTED_REQUEST" if exc.args == ("UNSUPPORTED_REQUEST",) else "INVALID_REQUEST"
        emit({"frame": "REJECT", "request_sha256": binding, "code": code})
        return 0
    emit({"frame": "BOUND", "request_sha256": binding})
    before = time.monotonic_ns()
    if role in (*PLATE_OPERATIONS, *INTERFACE_OPERATIONS, *NONSEPARABLE_OPERATIONS, *COPULA_OPERATIONS,
                *UNEQUAL_OPERATIONS, *STUDENT_T_OPERATIONS, *LAYERED_OPERATIONS, *ELLIPTICAL_OPERATIONS):
        result = mod.run(role)
    elif mod:
        result = mod.run()
    else:
        result = fixed_probe(role, file_fd)
    elapsed = time.monotonic_ns() - before
    if file_fd is not None:
        os.close(file_fd)
    serial = time.monotonic_ns()
    result_bytes = canonical(result)
    if role in RESULT_LIMITS:
        from asc.registered_results import decode_result
        decode_result(result_bytes, RESULT_LIMITS[role])
    emit({"frame": "RESULT", "request_sha256": binding, "result_sha256": digest(result_bytes),
          "result": result, "result_bytes": len(result_bytes), "compute_verify_ns": elapsed,
          "serialize_digest_ns": time.monotonic_ns() - serial, "blas_threads": threads(),
          "linux_threads": len(os.listdir("/proc/self/task"))})
    return 0


if __name__ == "__main__":
    sys.exit(child())
