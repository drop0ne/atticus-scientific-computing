"""Fixed synthetic Windows Job workloads. The supervisor opens the start gate."""
import os
import sys


def main():
    # The interpreter bootstrap may run before assignment. A closed gate exits
    # immediately. Workload imports, probes, and output all follow this read.
    if sys.stdin.buffer.read(1) != b"G":
        return 3
    import ctypes as ct
    import json
    import subprocess
    import time

    import msvcrt
    msvcrt.setmode(1, os.O_BINARY)
    workload = sys.argv[1]
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    os.write(1, b"READY\n")
    if workload == "membership":
        inside = ct.c_int32()
        kernel.IsProcessInJob.argtypes = [ct.c_void_p, ct.c_void_p, ct.POINTER(ct.c_int32)]
        if not kernel.IsProcessInJob(ct.c_void_p(-1), None, ct.byref(inside)):
            return 4
        observation = {"is_in_job": bool(inside.value)}
    elif workload == "memory":
        requested = 256 * 1024 * 1024
        kernel.VirtualAlloc.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_uint32, ct.c_uint32]
        kernel.VirtualAlloc.restype = ct.c_void_p
        ct.set_last_error(0)
        address = kernel.VirtualAlloc(None, requested, 0x1000 | 0x2000, 0x04)
        error = ct.get_last_error() if address is None else 0
        if address:
            kernel.VirtualFree.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_uint32]
            kernel.VirtualFree(address, 0, 0x8000)
        observation = {"allocation_denied": address is None, "requested_bytes": requested,
                       "native_error": error}
    elif workload == "descendant":
        # The inert leaf exits without receiving the gate byte. No socket,
        # shell, arbitrary program, caller-provided path or payload is used.
        try:
            leaf = subprocess.Popen([sys.executable, "-I", "-S", "-B", __file__, "leaf"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True)
        except OSError as exc:
            observation = {"creation_denied": True, "native_error": exc.winerror}
        else:
            leaf.wait(timeout=3)
            observation = {"creation_denied": False, "native_error": 0}
    elif workload in ("cleanup", "timeout"):
        time.sleep(60)
        return 5
    elif workload == "flood":
        while True:
            os.write(1, b"x" * 4096)
    else:
        return 2
    os.write(1, json.dumps(observation, separators=(",", ":")).encode("ascii") + b"\n")
    # Remain a live job member until the parent samples native peak commit.
    return 0 if sys.stdin.buffer.read(1) == b"F" else 6


if __name__ == "__main__":
    sys.exit(main())
