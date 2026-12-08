"""Four fixed ASC computations in measured Windows Jobs and a temporary AppContainer."""
import ctypes as ct
import hashlib
import json
from pathlib import Path
import platform
import sys
import time

from . import dev_windows_appcontainer as container
from . import dev_windows_combined as combined
from . import dev_windows_job as jobs
from .dev_windows_arithmetic_check import verify_fixed_result
from .dev_windows_python_child import fixed_request
from .dev_windows_staging import stage_python
from .resources import plan_resources


_CASES = ("add", "multiply", "divide", "gcd")
_ROOT = Path(__file__).resolve().parents[1]
_SOURCES = ("asc/dev_windows_python.py", "asc/dev_windows_python_child.py",
            "asc/dev_windows_appcontainer.py", "asc/dev_windows_combined.py",
            "asc/dev_windows_job.py", "asc/dev_windows_staging.py",
            "asc/dev_windows_arithmetic_check.py")


def _run_case(api, native, cwd, staged, sid, name, case):
    """Start one reviewed fixture in a new job and preserve its native readbacks."""
    payload = fixed_request(case)
    limits = plan_resources(payload)["effective_limits"]
    usage = {"worker_pid": None, "exit_code": None, "wall_ns": None, "execution_wall_ns": None,
             "worker_reaped": False,
             "peak_process_memory_bytes": None, "peak_job_memory_bytes": None}
    observations = {}
    identity = {}
    row = {"case": case, "status": "UNAVAILABLE", "code": "CONTROL_UNAVAILABLE",
           "request_sha256": hashlib.sha256(payload).hexdigest(), "worker_request_sha256": None,
           "expected": None, "observed": None, "limits": limits, "usage": usage,
           "observations": observations, "identity": identity,
           "checks": dict.fromkeys(("mathematical", "numerical", "physical", "empirical"), "NOT_RUN")}
    start = time.monotonic_ns()
    deadline = start + limits["wall_time_ms"] * 1_000_000
    try:
        if limits["memory_bytes"] != jobs.MEMORY_LIMIT_BYTES or limits["result_bytes"] < 4:
            raise container._Unavailable("FIXTURE_RESOURCE_LIMIT_MISMATCH")
        job = jobs._checked(native.CreateJobObjectW(None, None))
        try:
            jobs._configure(native, job)

            def before_resume(_api, proc):
                program = combined._attach_measured_job(
                    native, proc, job, staged.executable, observations, usage, deadline)
                if program != staged.identity["files_sha256"]["python.exe"]:
                    raise container._Unavailable("STAGED_PROGRAM_IDENTITY_MISMATCH")
                identity.update(program_sha256=program, broker_python_version=platform.python_version(),
                                stage_manifest_sha256=staged.identity["manifest_sha256"])

            def wait_for_exit(context, proc):
                finished = combined._wait_measured(context, proc, native, job, deadline, usage)
                usage["execution_wall_ns"] = finished - start

            code = container._launch_confined(api, {"SystemRoot": str(cwd.parent)}, cwd, observations,
                                              sid, name, workload="python", staged=staged, case=case,
                                              before_resume=before_resume, wait_for_exit=wait_for_exit)
        finally:
            jobs._checked(native.CloseHandle(job))
        combined._verify_process_evidence(observations, usage)
        if (usage["exit_code"] != code or not identity or type(usage["execution_wall_ns"]) is not int
                or not 0 < usage["execution_wall_ns"] <= limits["wall_time_ms"] * 1_000_000):
            raise container._Unavailable("PYTHON_WORKER_EVIDENCE_INCOMPLETE")
        observations["cleanup_completed"] = True
        refused = {121: "CHILD_RUNTIME_OR_MODE", 122: "CHILD_SEARCH_PATH_UNVERIFIED",
                   123: "CHILD_SOURCE_DENIAL_INCONCLUSIVE", 124: "CHILD_SOURCE_WRITABLE"}
        if code in refused:
            raise container._Unavailable(refused[code])
        # Acceptance is deferred until all staged bytes have been read back again.
        row.update(status="PENDING", code="STAGE_READBACK_PENDING")
    except container._Unavailable as failure:
        row.update(code=failure.step, native_error=failure.error)
    except (OSError, AttributeError) as failure:
        row.update(code="CONTROL_UNAVAILABLE", native_error=getattr(failure, "winerror", None))
    finally:
        usage["wall_ns"] = time.monotonic_ns() - start
    return row


def _accept_case(row, stage_identity):
    """Verify the native result and its binding to the measured read-only fixture."""
    program = row["identity"].get("program_sha256")
    if (program != stage_identity["files_sha256"]["python.exe"]
            or row["identity"].get("stage_manifest_sha256") != stage_identity["manifest_sha256"]):
        raise container._Unavailable("STAGE_IDENTITY_MISMATCH")
    checked = verify_fixed_result(row["case"], fixed_request(row["case"]), row["usage"]["exit_code"])
    if checked["request_sha256"] != row["request_sha256"] or checked["worker_request_sha256"] is not None:
        raise container._Unavailable("FIXTURE_IDENTITY_MISMATCH")
    row.update(checked)
    if checked["observed"] is not None:
        row["checks"].update(mathematical=checked["status"], numerical="NOT_APPLICABLE",
                             physical="NOT_APPLICABLE", empirical="NOT_APPLICABLE")


def run_python_trial():
    """Run four hard-coded synthetic requests, returning a measured developer receipt.

    No operands, programs, network destinations or paths are accepted from a caller.
    The single bounded native exit word supplies each observed scalar. No child
    digest is transmitted. The broker hashes each fixed request for reproduction.
    """
    result = {"schema_version": 1, "scope": "WINDOWS_CPYTHON_ARITHMETIC_TRIAL",
              "backend": "CPYTHON_ASC_COMPUTE_TRUSTED", "status": "UNAVAILABLE",
              "code": "UNSUPPORTED_PLATFORM", "cases": [], "stage_identity": {},
              "source_sha256": {}, "cleanup_completed": False, "filesystem": "UNVERIFIED",
              "network": "UNVERIFIED", "production_enabled": False,
              "windows_dispatch_enabled": False, "untrusted_execution": False}
    if (sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64")
            or ct.sizeof(ct.c_void_p) != 8):
        return result
    if not container._pinned_runtime():
        result["code"] = "UNSUPPORTED_RUNTIME"
        return result
    try:
        result["source_sha256"] = {path: combined._digest(_ROOT / path) for path in _SOURCES}
        api, native = container._WinAPI(), jobs._native()
        directory = ct.create_unicode_buffer(32768)
        length = api.GetSystemDirectoryW(directory, len(directory))
        if not 0 < length < len(directory):
            raise container._Unavailable("SYSTEM_DIRECTORY", ct.get_last_error())
        cwd = Path(directory.value)
        with container._temporary_profile(api) as (sid, name):
            with stage_python(sid, name) as staged:
                result["stage_identity"] = staged.identity
                if staged.identity.get("pre_launch_readback") is not True:
                    raise container._Unavailable("STAGE_PRE_LAUNCH_UNVERIFIED")
                for case in _CASES:
                    row = _run_case(api, native, cwd, staged, sid, name, case)
                    result["cases"].append(row)
                    if row["status"] != "PENDING":
                        break
        result["cleanup_completed"] = True
        if result["stage_identity"].get("post_run_readback") is not True:
            raise container._Unavailable("STAGE_POST_RUN_UNVERIFIED")
        for row in result["cases"]:
            if row["status"] == "PENDING":
                _accept_case(row, result["stage_identity"])
        for row in result["cases"]:
            if row["status"] != "PASS":
                result.update(status=row["status"], code=row["code"])
                return result
        if len(result["cases"]) != len(_CASES):
            raise container._Unavailable("FIXTURE_COVERAGE_INCOMPLETE")
        result.update(status="PASS", code=None)
    except container._Unavailable as failure:
        result.update(code=failure.step, native_error=failure.error)
    except (OSError, AttributeError) as failure:
        result.update(code="CONTROL_UNAVAILABLE", native_error=getattr(failure, "winerror", None))
    finally:
        for row in result["cases"]:
            if row["status"] == "PENDING":
                row.update(status="UNAVAILABLE", code=result["code"])
    return result


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This fixed trial takes no arguments")
    receipt = run_python_trial()
    print(json.dumps(receipt, sort_keys=True))
    raise SystemExit({"PASS": 0, "FAIL": 1, "UNAVAILABLE": 2}[receipt["status"]])
