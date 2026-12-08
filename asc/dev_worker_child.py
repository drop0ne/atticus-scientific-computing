"""Fixed Linux worker for the local ASC developer harness. No request-supplied code."""
import ctypes as ct
import errno
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import socket
import sys
import time

# The supervisor starts the absolute script in isolated, no-site mode.
ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))
from asc.contracts import ContractError, MAX_REQUEST_BYTES
from asc.dev_arithmetic import OutputLimitError, compute_trusted
from asc.dev_worker import measure_identity


class Instruction(ct.Structure):
    _fields_ = [("code", ct.c_ushort), ("jt", ct.c_ubyte),
                ("jf", ct.c_ubyte), ("k", ct.c_uint32)]


class Filter(ct.Structure):
    _fields_ = [("length", ct.c_ushort), ("instructions", ct.POINTER(Instruction))]


def checked_prctl(libc, option, argument):
    """Apply a Linux process control or abort before evaluating any request."""
    if libc.prctl(option, argument, 0, 0, 0) != 0:
        raise OSError(ct.get_errno(), "required prctl failed")


def install_filter(libc):
    """Allow only x86-64 pipe I/O, allocator, timing, signal return and exit."""
    # Linux UAPI seccomp_data begins with u32 nr at 0 and u32 arch at 4.
    load_word, equal, ret = 0x20, 0x15, 0x06
    arch_x86_64, kill, allow, deny = 0xC000003E, 0x80000000, 0x7FFF0000, 0x00050000
    code = [Instruction(load_word, 0, 0, 4), Instruction(equal, 1, 0, arch_x86_64),
            Instruction(ret, 0, 0, kill), Instruction(load_word, 0, 0, 0)]
    # __NR_* from Linux arch/x86/entry/syscalls/syscall_64.tbl.
    allowed = {
        0: "read", 1: "write", 3: "close", 9: "mmap", 11: "munmap", 12: "brk",
        15: "rt_sigreturn", 25: "mremap", 28: "madvise", 35: "nanosleep",
        60: "exit", 202: "futex", 228: "clock_gettime", 230: "clock_nanosleep",
        231: "exit_group",
    }
    for number in allowed:
        code.extend([Instruction(equal, 0, 1, number), Instruction(ret, 0, 0, allow)])
    code.append(Instruction(ret, 0, 0, deny | errno.EPERM))
    instructions = (Instruction * len(code))(*code)
    program = Filter(len(code), instructions)
    checked_prctl(libc, 38, 1)  # PR_SET_NO_NEW_PRIVS
    if libc.prctl(39, 0, 0, 0, 0) != 1:  # PR_GET_NO_NEW_PRIVS
        raise RuntimeError("no_new_privs readback failed")
    if libc.prctl(22, 2, ct.byref(program), 0, 0) != 0:  # PR_SET_SECCOMP, FILTER
        raise OSError(ct.get_errno(), "required seccomp filter unavailable")


def probe_io():
    """Observe errno for a harmless existing file and an unopened network socket."""
    try:
        fd = os.open("/dev/null", os.O_RDONLY)
    except OSError as exc:
        filesystem_errno = exc.errno
    else:
        os.close(fd)
        filesystem_errno = 0
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except OSError as exc:
        network_errno = exc.errno
    else:
        sock.close()
        network_errno = 0
    return {"filesystem_errno": filesystem_errno, "network_errno": network_errno}


def probe_descendant():
    """Check the single-process invariant. A child from an unexpected success exits."""
    try:
        pid = os.fork()
    except OSError as exc:
        return {"fork_errno": exc.errno}
    if pid == 0:
        os._exit(91)
    return {"fork_errno": 0}


def emit(record):
    """Write one bounded newline-delimited protocol frame, including short writes."""
    data = memoryview(json.dumps(record, separators=(",", ":")).encode("ascii") + b"\n")
    while data:
        data = data[os.write(1, data):]


def run():
    kind, memory_text, parent_text = sys.argv[1:]
    memory = int(memory_text)
    libc = ct.CDLL(None, use_errno=True)
    checked_prctl(libc, 1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    delivery = ct.c_int()
    checked_prctl(libc, 2, ct.byref(delivery))  # PR_GET_PDEATHSIG
    if delivery.value != signal.SIGKILL or os.getppid() != int(parent_text):
        return 71
    if resource.getrlimit(resource.RLIMIT_AS) != (memory, memory):
        return 72
    os.environ.clear()  # CPython may have set LC_CTYPE during locale coercion.
    if kind == "local_math":
        # Load the allowlisted implementations before the file-access filter.
        from asc.local_kernel import compute, decode_local
    if kind == "scalar_chain":
        from asc.dev_scalar_chain import compute_chain
    measured = measure_identity(local_math=kind == "local_math", scalar_chain=kind == "scalar_chain")
    # Bootstrap imports and some Python builds open their own descriptors.
    # Close them too, even though Popen already closes inherited descriptors.
    with os.scandir("/proc/self/fd") as listing:
        extra = [int(item.name) for item in listing if int(item.name) > 2]
    for fd in extra:
        try:
            os.close(fd)
        except OSError as exc:
            if exc.errno != errno.EBADF:  # transient scandir descriptor
                raise
    if len(os.listdir("/proc/self/task")) != 1:
        return 74
    install_filter(libc)
    io, creation = probe_io(), probe_descendant()
    if set(io.values()) != {errno.EPERM} or creation["fork_errno"] != errno.EPERM:
        return 75
    emit({"ready": True, "identity": measured, "controls": {
        "memory_bytes": memory, "parent_death_signal": "SIGKILL", "no_new_privs": True, "seccomp": "x86_64-allowlist-v1",
        "process_creation": "DENIED", "filesystem": "DENIED", "network": "DENIED",
        "environment_keys": sorted(os.environ),
    }})
    # No request has been read before the hard controls and readbacks above.
    payload = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    binding = hashlib.sha256(payload).hexdigest()
    output, code, observations = None, None, {}
    try:
        if kind == "arithmetic":
            output = compute_trusted(payload)
        elif kind == "local_math":
            output = compute(decode_local(payload))
        elif kind == "scalar_chain":
            output, code, observations = compute_chain(payload)
        elif kind == "timeout":
            # Acknowledge this exact request after confinement, immediately before waiting.
            emit({"probe_started": "timeout", "request_sha256": binding})
            time.sleep(60)
        elif kind == "memory":
            try:
                bytearray(memory + 1)
            except MemoryError:
                code, observations = "MEMORY_LIMIT", {"allocation_denied": True}
            else:
                return 1
        elif kind == "flood":
            while True:
                os.write(1, b"x" * 4096)
        elif kind == "io":
            observations = io
        elif kind == "descendant":
            observations = creation
        elif kind == "environment":
            observations = {"keys": sorted(os.environ)}
        else:
            return 1
    except OutputLimitError:
        code = "OUTPUT_LIMIT_EXCEEDED"
    except ContractError:
        code = "INVALID_OPERATION"
    except MemoryError:
        code = "MEMORY_LIMIT"
    emit({"request_sha256": binding, "output": output, "code": code,
          "observations": observations})
    return 0


if __name__ == "__main__":
    try:
        exit_code = run()
    except Exception:
        # Fail closed without printing paths, partial operands or caller data.
        exit_code = 70
    os._exit(exit_code)
