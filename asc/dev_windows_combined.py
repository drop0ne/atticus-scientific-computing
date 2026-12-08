"""One exact integer computed inside a Windows Job and a zero-capability AppContainer."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

from . import dev_windows_appcontainer as container
from . import dev_windows_job as jobs


def _digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _euclid(a, b):
    """Independent integer oracle for the fixed nonnegative synthetic operands."""
    while b:
        a, b = b, a % b
    return a


def _image_identity(native, proc, expected):
    """Bind the suspended process handle to its PID and actual executable image."""
    native.GetProcessId.argtypes = [ct.c_void_p]
    native.GetProcessId.restype = ct.c_uint32
    native.QueryFullProcessImageNameW.argtypes = [
        ct.c_void_p, ct.c_uint32, ct.POINTER(ct.c_wchar), ct.POINTER(ct.c_uint32),
    ]
    native.QueryFullProcessImageNameW.restype = ct.c_int32
    pid = jobs._checked(native.GetProcessId(proc.handle))
    image = ct.create_unicode_buffer(32768)
    size = ct.c_uint32(len(image))
    jobs._checked(native.QueryFullProcessImageNameW(proc.handle, 0, image, ct.byref(size)))
    path = Path(image.value)
    if pid != proc.pid or not path.samefile(expected):
        raise container._Unavailable("PROCESS_IMAGE_OR_PID_MISMATCH")
    return pid, _digest(path)


def _wait_measured(api, proc, native, job, deadline_ns, usage):
    """Collect live job commit high-water readings until the specific process exits."""
    peak_process = peak_job = 0
    while time.monotonic_ns() < deadline_ns:
        state = api.WaitForSingleObject(proc.handle, 0)
        if state == 0:
            observed_exit_ns = time.monotonic_ns()
            usage["worker_reaped"] = True
            break
        if state != 258:  # WAIT_TIMEOUT means the worker remains live.
            raise container._Unavailable("COMBINED_PROCESS_WAIT", ct.get_last_error())
        sample = jobs._query(native, job, 9, jobs._ExtendedLimits)
        peak_process = max(peak_process, sample.PeakProcessMemoryUsed)
        peak_job = max(peak_job, sample.PeakJobMemoryUsed)
        time.sleep(0.005)
    else:
        raise container._Unavailable("COMBINED_DEADLINE")
    # Preserve native measurements and the actual exit, including failed
    # budget checks. An observed exit alone never establishes arithmetic PASS.
    observed_exit = ct.c_uint32()
    container._checked(api.GetExitCodeProcess(proc.handle, ct.byref(observed_exit)), "COMBINED_EXIT")
    usage["exit_code"] = observed_exit.value
    usage.update(live_peak_process_memory_bytes=peak_process, live_peak_job_memory_bytes=peak_job)
    terminal = jobs._query(native, job, 9, jobs._ExtendedLimits)
    usage.update(peak_process_memory_bytes=max(peak_process, terminal.PeakProcessMemoryUsed),
                 peak_job_memory_bytes=max(peak_job, terminal.PeakJobMemoryUsed))
    if not all(0 < usage[key] <= jobs.MEMORY_LIMIT_BYTES for key in (
            "live_peak_process_memory_bytes", "live_peak_job_memory_bytes",
            "peak_process_memory_bytes", "peak_job_memory_bytes")):
        raise container._Unavailable("LIVE_JOB_MEMORY_UNVERIFIED")
    if observed_exit_ns > deadline_ns:
        raise container._Unavailable("COMBINED_DEADLINE")
    return observed_exit_ns


def _verify_process_evidence(obs, usage):
    """Require token, job, same-PID, exit and memory readbacks for one worker."""
    pid = usage["worker_pid"]
    expected_job = {"assignment_verified": True, "kill_on_job_close": True, "active_process_limit": 1,
                    "process_memory_limit_bytes": jobs.MEMORY_LIMIT_BYTES,
                    "job_memory_limit_bytes": jobs.MEMORY_LIMIT_BYTES, "breakaway_allowed": False}
    token = {"is_appcontainer": True, "package_sid_matches": True, "capability_count": 0}
    peaks = ("peak_process_memory_bytes", "peak_job_memory_bytes",
             "live_peak_process_memory_bytes", "live_peak_job_memory_bytes")
    if (type(pid) is not int or pid <= 0 or obs.get("token_pid") != pid or obs.get("job_pid") != pid
            or obs.get("token") != token or obs.get("job_controls") != expected_job
            or obs.get("active_processes") != 1 or usage["worker_reaped"] is not True
            or not all(type(usage.get(key)) is int and 0 < usage[key] <= jobs.MEMORY_LIMIT_BYTES for key in peaks)):
        raise container._Unavailable("COMBINED_EVIDENCE_INCOMPLETE")


def _verify_evidence(result):
    """An arithmetic reply is admissible only with complete same-process evidence."""
    _verify_process_evidence(result["observations"], result["usage"])
    identity = result["identity"]
    if (len(identity.get("program_sha256", "")) != 64 or len(identity.get("source_sha256", {})) != 3
            or len(identity.get("script_sha256", "")) != 64):
        raise container._Unavailable("COMBINED_EVIDENCE_INCOMPLETE")


def _attach_measured_job(native, proc, job, executable, observations, usage, deadline):
    """Attach the suspended, token-verified process before permitting any code to run."""
    pid, image_digest = _image_identity(native, proc, executable)
    usage["worker_pid"] = pid
    observations["token_pid"] = pid
    controls = jobs._assign(proc, job, native)
    active = jobs._query(native, job, 1, jobs._Accounting).ActiveProcesses
    if active != 1 or time.monotonic_ns() >= deadline:
        raise container._Unavailable("COMBINED_PRESTART_CHECK")
    observations.update(job_pid=pid, job_controls=controls, active_processes=active)
    return image_digest


def run_combined_trial():
    """Compute GCD(84, 30) in one fixed .NET process and verify it by Euclid.

    No caller-supplied operands, executable, code or handles are accepted. This
    measures one synthetic example; it grants no production or worker dispatch.
    """
    operands = [84, 30]
    expected = _euclid(*operands)
    usage = {"worker_pid": None, "wall_ns": None, "exit_code": None, "worker_reaped": False,
             "peak_job_memory_bytes": None, "peak_process_memory_bytes": None}
    checks = dict.fromkeys(("mathematical", "numerical", "physical", "empirical"), "NOT_RUN")
    observations = {}
    result = {"schema_version": 1, "scope": "WINDOWS_COMBINED_GCD_TRIAL",
              "backend": "WINDOWS_POWERSHELL_DOTNET_BIGINTEGER", "inputs": operands,
              "expected": expected, "observed": None, "status": "UNAVAILABLE",
              "code": "UNSUPPORTED_PLATFORM", "checks": checks, "usage": usage,
              "identity": {}, "observations": observations, "network": "UNVERIFIED",
              "filesystem": "UNVERIFIED", "production_enabled": False,
              "windows_dispatch_enabled": False, "untrusted_execution": False}
    if (sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64")
            or ct.sizeof(ct.c_void_p) != 8):
        return result
    if not container._pinned_runtime():
        result["code"] = "UNSUPPORTED_RUNTIME"
        return result
    start = time.monotonic_ns()
    deadline = start + 15_000_000_000
    try:
        api, native = container._WinAPI(), jobs._native()
        directory = ct.create_unicode_buffer(32768)
        length = api.GetSystemDirectoryW(directory, len(directory))
        if not 0 < length < len(directory):
            raise container._Unavailable("SYSTEM_DIRECTORY", ct.get_last_error())
        cwd = Path(directory.value)
        executable = Path(container._fixed_command(cwd, workload="gcd")[0])
        env = {"SystemRoot": str(cwd.parent), "windir": str(cwd.parent),
               "PSModulePath": str(executable.parent / "Modules")}
        root = Path(__file__).resolve().parents[1]
        files = ("asc/dev_windows_combined.py", "asc/dev_windows_appcontainer.py", "asc/dev_windows_job.py")
        identity = {"source_sha256": {name: _digest(root / name) for name in files},
                    "script_sha256": hashlib.sha256(container._GCD_SCRIPT.encode("utf-8")).hexdigest(),
                    "broker_python_version": platform.python_version(),
                    "windows_build": sys.getwindowsversion().build}
        job = jobs._checked(native.CreateJobObjectW(None, None))
        try:
            jobs._configure(native, job)

            def before_resume(_api, proc):
                identity["program_sha256"] = _attach_measured_job(
                    native, proc, job, executable, observations, usage, deadline)
                result["identity"] = identity

            def wait_for_exit(context, proc):
                _wait_measured(context, proc, native, job, deadline, usage)

            exit_code = container._run_restricted(api, env, cwd, observations, workload="gcd",
                                                  before_resume=before_resume, wait_for_exit=wait_for_exit)
        finally:
            jobs._checked(native.CloseHandle(job))
        usage["exit_code"] = exit_code
        observations["cleanup_completed"] = True
        _verify_evidence(result)
        if not 0x47430000 <= exit_code <= 0x4743007F:
            raise container._Unavailable("GCD_BACKEND_OR_EXIT_PROTOCOL")
        value = exit_code - 0x47430000
        result["observed"] = value
        correct = value == expected
        checks.update(mathematical="PASS" if correct else "FAIL", numerical="NOT_APPLICABLE",
                      physical="NOT_APPLICABLE", empirical="NOT_APPLICABLE")
        result.update(status="PASS" if correct else "FAIL", code=None if correct else "GCD_MISMATCH")
    except container._Unavailable as failure:
        result.update(code=failure.step, native_error=failure.error)
    except (OSError, AttributeError) as failure:
        result.update(code="CONTROL_UNAVAILABLE", native_error=getattr(failure, "winerror", None))
    finally:
        usage["wall_ns"] = time.monotonic_ns() - start
    return result


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This fixed trial takes no arguments")
    row = run_combined_trial()
    print(json.dumps(row, sort_keys=True))
    raise SystemExit({"PASS": 0, "FAIL": 1, "UNAVAILABLE": 2}[row["status"]])
