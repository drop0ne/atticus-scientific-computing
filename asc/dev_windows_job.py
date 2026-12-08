"""Fixed trusted Windows Job Object controls trial; no arithmetic or public dispatch."""
import ctypes as ct
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time

MEMORY_LIMIT_BYTES = 128 * 1024 * 1024
OUTPUT_LIMIT_BYTES = 65536
TIMEOUT_MS = 1000
_STARTUP_MS = 10000
WORKLOADS = ("membership", "memory", "descendant", "cleanup", "flood", "timeout")
_CHILD = Path(__file__).with_name("dev_windows_child.py").resolve()
_DWORD, _BOOL, _HANDLE = ct.c_uint32, ct.c_int32, ct.c_void_p
_ACTIVE_PROCESS, _PROCESS_MEMORY, _JOB_MEMORY = 0x8, 0x100, 0x200
_BREAKAWAY, _SILENT_BREAKAWAY, _KILL_ON_CLOSE = 0x800, 0x1000, 0x2000
_REQUIRED = _ACTIVE_PROCESS | _PROCESS_MEMORY | _JOB_MEMORY | _KILL_ON_CLOSE


class _BasicLimits(ct.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ct.c_int64), ("PerJobUserTimeLimit", ct.c_int64),
                ("LimitFlags", _DWORD), ("MinimumWorkingSetSize", ct.c_size_t),
                ("MaximumWorkingSetSize", ct.c_size_t), ("ActiveProcessLimit", _DWORD),
                ("Affinity", ct.c_size_t), ("PriorityClass", _DWORD), ("SchedulingClass", _DWORD)]


class _ExtendedLimits(ct.Structure):
    _fields_ = [("BasicLimitInformation", _BasicLimits), ("IoInfo", ct.c_uint64 * 6),
                ("ProcessMemoryLimit", ct.c_size_t), ("JobMemoryLimit", ct.c_size_t),
                ("PeakProcessMemoryUsed", ct.c_size_t), ("PeakJobMemoryUsed", ct.c_size_t)]


class _Accounting(ct.Structure):
    _fields_ = [("Times", ct.c_int64 * 4), ("TotalPageFaultCount", _DWORD),
                ("TotalProcesses", _DWORD), ("ActiveProcesses", _DWORD),
                ("TotalTerminatedProcesses", _DWORD)]


def _native():
    api = ct.WinDLL("kernel32", use_last_error=True)
    pointers = ct.POINTER
    functions = {
        "CreateJobObjectW": (_HANDLE, [ct.c_void_p, ct.c_wchar_p]),
        "SetInformationJobObject": (_BOOL, [_HANDLE, ct.c_int, ct.c_void_p, _DWORD]),
        "QueryInformationJobObject": (_BOOL, [_HANDLE, ct.c_int, ct.c_void_p, _DWORD, pointers(_DWORD)]),
        "OpenProcess": (_HANDLE, [_DWORD, _BOOL, _DWORD]),
        "AssignProcessToJobObject": (_BOOL, [_HANDLE, _HANDLE]),
        "IsProcessInJob": (_BOOL, [_HANDLE, _HANDLE, pointers(_BOOL)]),
        "CloseHandle": (_BOOL, [_HANDLE]),
        "PeekNamedPipe": (_BOOL, [_HANDLE, ct.c_void_p, _DWORD, pointers(_DWORD),
                                   pointers(_DWORD), pointers(_DWORD)]),
        "GetWindowsDirectoryW": (ct.c_uint, [ct.POINTER(ct.c_wchar), ct.c_uint]),
    }
    for name, (result, arguments) in functions.items():
        fn = getattr(api, name)
        fn.argtypes, fn.restype = arguments, result
    return api


def _checked(value):
    if not value:
        raise ct.WinError(ct.get_last_error())
    return value


def _query(native, job, info_class, record_type):
    info = record_type()
    size = _DWORD()
    _checked(native.QueryInformationJobObject(job, info_class, ct.byref(info),
                                              ct.sizeof(info), ct.byref(size)))
    if size.value != ct.sizeof(info):
        raise OSError("unexpected Windows Job information size")
    return info


def _configure(native, job):
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = _REQUIRED
    limits.BasicLimitInformation.ActiveProcessLimit = 1
    limits.ProcessMemoryLimit = limits.JobMemoryLimit = MEMORY_LIMIT_BYTES
    _checked(native.SetInformationJobObject(job, 9, ct.byref(limits), ct.sizeof(limits)))


def _assign(process, job, native):
    """Read back this particular job and limits before permitting probe execution."""
    # PROCESS_SET_QUOTA, PROCESS_TERMINATE and PROCESS_QUERY_INFORMATION.
    handle = _checked(native.OpenProcess(0x100 | 0x1 | 0x400, False, process.pid))
    try:
        _checked(native.AssignProcessToJobObject(job, handle))
        member = _BOOL()
        _checked(native.IsProcessInJob(handle, job, ct.byref(member)))
    finally:
        _checked(native.CloseHandle(handle))
    info = _query(native, job, 9, _ExtendedLimits)
    basic = info.BasicLimitInformation
    if (not member.value or basic.LimitFlags & _REQUIRED != _REQUIRED
            or basic.LimitFlags & (_BREAKAWAY | _SILENT_BREAKAWAY)
            or basic.ActiveProcessLimit != 1 or info.ProcessMemoryLimit != MEMORY_LIMIT_BYTES
            or info.JobMemoryLimit != MEMORY_LIMIT_BYTES):
        raise OSError("required Windows Job control readback failed")
    return {"assignment_verified": bool(member.value), "kill_on_job_close": True,
            "active_process_limit": basic.ActiveProcessLimit,
            "process_memory_limit_bytes": info.ProcessMemoryLimit,
            "job_memory_limit_bytes": info.JobMemoryLimit, "breakaway_allowed": False}


def _read_output(pipe, handle, native, remaining):
    available = _DWORD()
    if not native.PeekNamedPipe(handle, None, 0, None, ct.byref(available), None):
        if ct.get_last_error() in (109, 232, 233):  # broken, closing or disconnected pipe
            return b""
        raise ct.WinError(ct.get_last_error())
    if not available.value:
        return b""
    return os.read(pipe.fileno(), min(remaining, available.value, 8192))


def _observe(process, native, workload, usage):
    """Poll bounded output until a terminal reply or a measured supervision event."""
    import msvcrt
    handle = msvcrt.get_osfhandle(process.stdout.fileno())
    deadline = time.monotonic_ns() + _STARTUP_MS * 1_000_000
    data = bytearray()
    ready_at = None
    while time.monotonic_ns() < deadline:
        chunk = _read_output(process.stdout, handle, native, OUTPUT_LIMIT_BYTES + 1 - len(data))
        data.extend(chunk)
        usage["output_bytes"] = len(data)
        if ready_at is None and data.startswith(b"READY\n"):
            ready_at = time.monotonic_ns()
            if workload == "cleanup":
                return "close", {}
            if workload == "timeout":
                deadline = ready_at + TIMEOUT_MS * 1_000_000
        if len(data) > OUTPUT_LIMIT_BYTES:
            if ready_at is not None and workload == "flood":
                return "output", {"output_ceiling_exceeded": True}
            raise ValueError("unexpected worker output overflow")
        if ready_at is not None and workload in ("membership", "memory", "descendant"):
            lines = data.splitlines()
            if len(lines) == 2 and data.endswith(b"\n"):
                # The fixed worker now blocks on its finish byte, keeping native
                # peak commit values observable while it is still in this job.
                return "reply", json.loads(lines[1])
        if process.poll() is not None:
            raise ValueError("worker exited before a verified live observation")
        if chunk:
            continue
        time.sleep(0.005)
    if workload == "timeout" and ready_at is not None:
        return "deadline", {"deadline_reached": True}
    raise TimeoutError("fixed trial startup or response deadline exceeded")


def _verify(workload, trigger, observed, active):
    if workload == "membership":
        if trigger != "reply" or observed != {"is_in_job": True} or active != 1:
            raise ValueError("job membership disagrees")
        observed["active_processes"] = active
    elif workload == "memory":
        if (trigger != "reply" or observed.get("allocation_denied") is not True
                or observed.get("requested_bytes") != 2 * MEMORY_LIMIT_BYTES
                or observed.get("native_error") not in (8, 1455, 1816)):
            raise ValueError("native committed-memory limit was not observed")
    elif workload == "descendant":
        if (trigger != "reply" or observed.get("creation_denied") is not True
                or observed.get("native_error") not in (5, 1816)):
            raise ValueError("active-process limit was not observed")
    elif trigger != {"cleanup": "close", "timeout": "deadline", "flood": "output"}[workload]:
        raise ValueError("expected Job termination trigger was absent")


def run_job_trial(kind):
    """Exercise one fixed control with synthetic data. No caller executable or scalar input.

    Return measured limits, observations, usage and a PASS/FAIL/UNAVAILABLE verdict.
    Unknown workload names raise ValueError before any child is created.
    """
    if type(kind) is not str or kind not in WORKLOADS:
        raise ValueError("unknown fixed Windows Job workload")
    usage = {"wall_ns": None, "worker_pid": None, "exit_code": None, "output_bytes": 0,
             "peak_job_memory_bytes": None, "peak_process_memory_bytes": None}
    result = {"schema_version": 1, "scope": "WINDOWS_JOB_OBJECT_TRIAL", "workload": kind,
              "production_enabled": False, "arithmetic_enabled": False, "filesystem": "UNVERIFIED",
              "network": "UNVERIFIED", "status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM",
              "controls": {}, "observations": {}, "usage": usage}
    if (sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}
            or struct.calcsize("P") != 8):
        return result
    import sysconfig
    pin = (_CHILD.parents[1] / ".python-version").read_text(encoding="ascii").strip()
    if (platform.python_implementation() != "CPython" or platform.python_version() != pin
            or sys.version_info.releaselevel != "final"
            or sysconfig.get_config_var("Py_GIL_DISABLED") not in (None, 0, "0", "", False)):
        result["code"] = "UNSUPPORTED_RUNTIME"
        return result
    start = time.monotonic_ns()
    job, process = None, None
    try:
        native = _native()
        job = _checked(native.CreateJobObjectW(None, None))
        _configure(native, job)
        directory = ct.create_unicode_buffer(32768)
        length = _checked(native.GetWindowsDirectoryW(directory, len(directory)))
        if length >= len(directory):
            raise OSError("Windows directory unavailable")
        # The trusted child's first action is to wait for our byte. EOF always
        # exits; on assignment/readback failure no probe can start.
        process = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(_CHILD), kind],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env={"SystemRoot": directory.value}, cwd=directory.value,
                                   close_fds=True, bufsize=0, creationflags=subprocess.CREATE_NO_WINDOW)
        usage["worker_pid"] = process.pid
        result["controls"] = _assign(process, job, native)
        active = _query(native, job, 1, _Accounting).ActiveProcesses
        if active != 1:
            raise OSError("expected exactly one gated worker")
        if process.poll() is not None or process.stdin.write(b"G") != 1:
            raise OSError("gated worker unavailable before start")
        trigger, observed = _observe(process, native, kind, usage)
        _verify(kind, trigger, observed, active)
        if process.poll() is not None:
            raise ValueError("worker exited before live Job measurement")
        info = _query(native, job, 9, _ExtendedLimits)
        usage.update(peak_job_memory_bytes=info.PeakJobMemoryUsed,
                     peak_process_memory_bytes=info.PeakProcessMemoryUsed)
        if not (0 < info.PeakJobMemoryUsed <= MEMORY_LIMIT_BYTES
                and 0 < info.PeakProcessMemoryUsed <= MEMORY_LIMIT_BYTES):
            raise ValueError("missing or inconsistent Job commit-charge high-water values")
        if trigger == "reply":
            if process.stdin.write(b"F") != 1:
                raise OSError("worker finish gate unavailable")
            process.stdin.close()
            if process.wait(timeout=5) != 0:
                raise ValueError("fixed worker failed after live measurement")
        elif process.poll() is not None:
            raise ValueError("fixed worker exited before last-handle cleanup")
        _checked(native.CloseHandle(job))
        job = None
        usage["exit_code"] = process.wait(timeout=5)
        if trigger == "close":
            observed["kill_on_close_observed"] = True
        observed["worker_reaped"] = True
        result.update(status="PASS", code=None, observations=observed)
    except (OSError, AttributeError, ValueError, subprocess.TimeoutExpired) as error:
        unavailable = not result["controls"]
        result.update(status="UNAVAILABLE" if unavailable else "FAIL",
                      code="CONTROL_UNAVAILABLE" if unavailable else "TRIAL_FAILED",
                      error_type=type(error).__name__, native_error=getattr(error, "winerror", None))
    finally:
        if job is not None:
            native.CloseHandle(job)
        if process is not None:
            process.stdin.close()
            if process.poll() is None:
                process.kill()
            usage["exit_code"] = process.wait(timeout=5)
            process.stdout.close()
        usage["wall_ns"] = time.monotonic_ns() - start
    return result
