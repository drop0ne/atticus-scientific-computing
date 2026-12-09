"""Supervise and verify the Linux fixed scientific trial envelopes."""
import argparse
import errno
import io
import math
import os
from pathlib import Path
import platform
import re
import selectors
import signal
import subprocess
import sys
import sysconfig
import tempfile
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from trials.native_profile import (DIAGNOSTIC, FILE, MEMORY, OUTPUT, PROBES, REQUEST, SCHEMA, SCIPY_ROLES,
                                  COPULA_OPERATIONS, INTERFACE_OPERATIONS, NONSEPARABLE_OPERATIONS,
                                  PLATE_OPERATIONS, RESULT_LIMITS, TARGETS,
                                  canonical, decode, digest)

from trials.layered_elliptical_operations import ELLIPTICAL_OPERATIONS, LAYERED_OPERATIONS, LAYERED_TRANSIENT_OPERATIONS
from trials.unequal_copula_operations import STUDENT_T_OPERATIONS, UNEQUAL_OPERATIONS

CHILD = ROOT / "trials/native_profile.py"
R35_OPERATIONS = ("controls", "dense", "evolution", "sparse", "heat")
R36_OPERATIONS = (*R35_OPERATIONS, "asymmetric", "spatial_controls", *PLATE_OPERATIONS)
R37_OPERATIONS = (*R36_OPERATIONS, *INTERFACE_OPERATIONS, "interface_controls", "thermal_poisson", "statistics")
R38_OPERATIONS = (*R37_OPERATIONS, *NONSEPARABLE_OPERATIONS, *COPULA_OPERATIONS)
R39_OPERATIONS = (*R38_OPERATIONS, *UNEQUAL_OPERATIONS, *STUDENT_T_OPERATIONS, "unequal_controls")
OPERATIONS = (*R39_OPERATIONS, *LAYERED_OPERATIONS, "layered_controls", *ELLIPTICAL_OPERATIONS)
EXPECTED = {"traits": "OK", "memory": "OK", "file": "OK", "cpu": "CPU_LIMIT", "wait": "DEADLINE",
            "cancel": "CANCELLED", "stdout": "OUTPUT_LIMIT", "stderr": "DIAGNOSTIC_LIMIT",
            "malformed": "INVALID_REQUEST", "unsupported": "UNSUPPORTED_REQUEST", "oversized": "INVALID_REQUEST", "cancel_evolution": "CANCELLED",
            "cancel_asymmetric": "CANCELLED", "cancel_interface": "CANCELLED", "cancel_unequal": "CANCELLED", "cancel_layered": "CANCELLED"}
SEQUENCE = (*PROBES, "traits")
CONTROL_SUITES = {"controls": SEQUENCE, "spatial_controls": ("cancel_asymmetric", "traits"),
                  "interface_controls": ("cancel_interface", "traits"), "unequal_controls": ("cancel_unequal", "traits"),
                  "layered_controls": ("cancel_layered", "traits")}
LEGACY_ENVELOPE = "ASC-NATIVE-TRIAL-1"
SPATIAL_ENVELOPE = "ASC-NATIVE-TRIAL-2"
INTERFACE_ENVELOPE = "ASC-NATIVE-TRIAL-3"
R38_ENVELOPE = "ASC-NATIVE-TRIAL-4"
R39_ENVELOPE = "ASC-NATIVE-TRIAL-5"
ENVELOPE = "ASC-NATIVE-TRIAL-6"
SCHEMA_OPERATIONS = {LEGACY_ENVELOPE: R35_OPERATIONS, SPATIAL_ENVELOPE: R36_OPERATIONS,
                     INTERFACE_ENVELOPE: R37_OPERATIONS, R38_ENVELOPE: R38_OPERATIONS,
                     R39_ENVELOPE: R39_OPERATIONS, ENVELOPE: OPERATIONS}
THERMAL_CHECKPOINT = {"cancel_asymmetric": "ROD_STEP", "cancel_interface": "INTERFACE_STEP",
                      "cancel_unequal": "UNEQUAL_STEP", "cancel_layered": "LAYERED_STEP"}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def request(role):
    if role == "oversized":
        return b" " * (REQUEST + 1)
    if role == "malformed":
        return b'{"schema":'
    return canonical({"schema": SCHEMA, "operation": "arbitrary" if role == "unsupported" else role})


def ceilings(role):
    return {"address_space": MEMORY, "cpu": 1 if role == "cpu" else 10, "regular_file": FILE,
            "core": 0, "wall_ms": 1500 if role == "wait" else 25000,
            "stdout": OUTPUT, "stderr": DIAGNOSTIC}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


# Bind the shared control/bootstrap closure, reviewed operation implementations,
# their independent checks, the pinned interpreter and dependency installation.
INPUTS = (
    ".python-version", "state/runtime.json", "requirements/numerical-evolution-linux-x86_64.txt",
    "asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py", "asc/dev_worker.py",
    "asc/dev_worker_child.py", "asc/registry.py", "asc/resources.py", "asc/evidence.py",
    "asc/numerical_arrays.py", "asc/dev_time_evolution.py", "trials/native_profile.py",
    "trials/dense_scaled.py", "trials/dense_scaled_cases.py", "trials/time_evolution.py",
    "trials/heat_rod.py", "trials/heat_rod_v1.json", "tools/verify_heat_rod.py", "tools/numerical_cycle.py",
    "trials/sparse_stencil.py", "tools/run_native_science.py", "tools/prepare_numerical_evolution.py",
    "tools/check_runtime.py", "tools/validate_state.py", "evidence/numerical_evolution_001/artifacts.json",
    "evidence/numerical_f1_001/pypi_provenance.json", "evidence/numerical_evolution_001/scipy_pypi_provenance.json",
    "tools/verify_dense_scaled.py", "tools/verify_sparse_stencil.py", "tools/verify_time_evolution.py",
)


def input_paths(operation, schema):
    """Return the reviewed, version-specific source closure for one finite operation."""
    need(operation in SCHEMA_OPERATIONS.get(schema, ()), "unknown envelope or operation")
    if schema == LEGACY_ENVELOPE:
        return INPUTS
    paths = (*INPUTS, "trials/spatial_operations.py")
    if operation in ("asymmetric", "spatial_controls"):
        paths += ("trials/asymmetric_rod.py", "trials/asymmetric_rod_v1.json",
                  "tools/verify_asymmetric_rod.py",)
    if operation in PLATE_OPERATIONS:
        paths += ("trials/heat_plate.py", "trials/heat_plate_v1.json",
                  "asc/spatial_mesh.py", "tools/verify_heat_plate.py")
    if schema in (INTERFACE_ENVELOPE, R38_ENVELOPE, R39_ENVELOPE, ENVELOPE):
        paths += ("trials/interface_operations.py",)
    if schema in (R38_ENVELOPE, R39_ENVELOPE, ENVELOPE):
        paths += ("trials/r38_operations.py",)
    if operation in (*INTERFACE_OPERATIONS, "interface_controls"):
        paths += ("trials/thermal_interface.py", "trials/thermal_interface_v1.json", "asc/spatial_mesh.py",
                  "tools/verify_thermal_interface.py")
    if operation == "thermal_poisson":
        paths += ("asc/thermal_descriptor.py", "asc/spatial_mesh.py", "trials/thermal_interface.py",
                  "trials/thermal_poisson.py", "trials/thermal_poisson_v1.json", "tools/verify_thermal_poisson.py")
    if operation in NONSEPARABLE_OPERATIONS:
        paths += ("asc/thermal_descriptor.py", "asc/spatial_mesh.py", "trials/thermal_interface.py",
                  "tools/verify_thermal_interface.py", "trials/nonseparable_heat_v1.json",
                  "trials/nonseparable_heat.py", "tools/verify_nonseparable_heat.py")
    if operation in COPULA_OPERATIONS:
        paths += ("trials/gaussian_copula_v1.json", "trials/gaussian_copula.py", "tools/verify_gaussian_copula.py")
    if operation == "statistics" or operation in COPULA_OPERATIONS:
        paths += ("trials/statistical_foundations.py", "trials/statistical_foundations_v1.json",
                  "tools/verify_statistical_foundations.py", "asc/statistical_arrays.py", "asc/uncertainty.py",
                  "asc/verification.py")
    if schema not in (R39_ENVELOPE, ENVELOPE):
        return paths
    # Common eager imports of the bound preparation/state validators.
    paths += ("trials/unequal_copula_operations.py", "tools/check_p05_registration.py", "state/unequal_student_preregistration.json",
              "asc/developer_acceptance.py", "asc/reference_acceptance.py", "asc/reference_artifacts.py",
              "asc/references.py", "asc/verification.py")
    if operation in (*UNEQUAL_OPERATIONS, "unequal_controls"):
        paths += ("asc/spatial_mesh.py", "asc/thermal_descriptor.py", "asc/registered_results.py",
                  "trials/nonseparable_heat.py", "trials/thermal_interface.py", "tools/verify_thermal_interface.py",
                  "trials/unequal_diffusivity_v1.json", "trials/unequal_diffusivity.py",
                  "tools/verify_unequal_diffusivity.py", "trials/unequal_diffusivity_reference_v1.json",
                  "trials/unequal_diffusivity_aux_reference_v1.json", "trials/unequal_equal_control_r38_capture.json",
                  "trials/unequal_cancel_reference_v1.json", "trials/unequal_copula_result_shapes_v1.json")
    if operation in STUDENT_T_OPERATIONS:
        paths += ("asc/registered_results.py", "trials/student_t_copula.py", "trials/student_t_copula_v1.json",
                  "tools/verify_student_t_copula.py", "trials/unequal_copula_result_shapes_v1.json",
                  "trials/statistical_foundations.py", "trials/statistical_foundations_v1.json",
                  "tools/verify_statistical_foundations.py", "asc/statistical_arrays.py",
                  "asc/uncertainty.py", "asc/verification.py")
    if schema == ENVELOPE:
        paths += ("trials/layered_elliptical_operations.py", "tools/check_r40_registration.py",
                  "state/component_registration_r40.json", "state/component_native_archive_contract.json")
        if "trials/thermal_interface.py" in paths:
            paths += ("asc/thermal_control_volume.py",)
        if "trials/nonseparable_heat.py" in paths:
            paths += ("asc/thermal_problem.py",)
        if operation in (*LAYERED_OPERATIONS, "layered_controls"):
            paths += ("asc/thermal_control_volume.py", "asc/thermal_problem.py", "asc/registered_results.py",
                      "trials/layered_thermal.py", "tools/verify_layered_thermal.py", "trials/layered_thermal_v1.json",
                      "trials/layered_steady_reference_v1.json", "docs/LAYERED_THERMAL_CONTRACT.md")
        if operation in (*LAYERED_TRANSIENT_OPERATIONS, "layered_controls"):
            paths += ("state/layered_transient_registration.json", "trials/layered_transient_v1.json",
                      "trials/layered_transient_reference_v1.json", "docs/LAYERED_TRANSIENT_VERIFICATION.md",
                      "evidence/r40_steady_gate/layered_steady.json", "evidence/r40_steady_gate/independent_steady.json",
                      "evidence/r40_steady_gate/steady_falsification.json", "evidence/r40_steady_gate/source_audit.json",
                      "evidence/r40_steady_gate/preparation.json", "evidence/r40_steady_gate/independent_reference_generator.py")
        if operation in ELLIPTICAL_OPERATIONS:
            paths += ("asc/elliptical.py", "asc/registered_results.py", "asc/statistical_arrays.py",
                      "trials/elliptical_conditioning.py", "tools/verify_elliptical_conditioning.py",
                      "trials/elliptical_conditioning_v1.json", "docs/ELLIPTICAL_CONDITIONING_CONTRACT.md",
                      "trials/statistical_foundations.py", "tools/verify_statistical_foundations.py",
                      "tools/elliptical_synthetic_bridge.py", "tools/synthetic_measurement_trial.py",
                      "trials/synthetic_measurement_v1.json", "asc/uncertainty.py", "asc/verification.py")
    return tuple(sorted(set(paths)))


def source(operation):
    """Hash the fixed local closure at run time outside the supervised deadline."""
    paths = input_paths(operation, ENVELOPE)
    revision = git("rev-parse", "HEAD")
    need(not git("status", "--porcelain", "--untracked-files=all"), "dirty producer checkout")
    hashes = {p: digest((ROOT / p).read_bytes()) for p in paths}
    need(source_matches(revision, hashes, paths), "worktree differs from immutable producer source")
    return {"revision": revision, "tree": git("rev-parse", revision + "^{tree}"), "sha256": hashes, "clean": True}


def source_matches(sha, hashes, paths):
    """Check captured file digests against immutable producer Git contents without executing them."""
    data = subprocess.check_output(["git", "archive", "--format=tar", sha, "--", *paths], cwd=ROOT, timeout=30)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        expected = {name: digest(tar.extractfile(name).read()) for name in paths}
    return expected == hashes


def check_ready(frame, role, caps):
    need(type(frame) is dict and set(frame) == {"frame", "limits", "controls", "versions", "blas_threads",
                                                 "native_import_ns", "bootstrap_ns"} and frame["frame"] == "READY", "readiness")
    need(frame["limits"] == {k: [caps[k], caps[k]] for k in ("address_space", "cpu", "regular_file", "core")}, "kernel limits")
    need(canonical(frame["controls"]) == canonical({"read_canary": True, "create_errno": errno.EPERM,
         "fork_errno": errno.EPERM, "ipv4_socket_errno": errno.EPERM, "ipv6_socket_errno": errno.EPERM,
         "Threads": 1, "Seccomp": 2, "NoNewPrivs": 1}), "worker control readback")
    expected = {"numpy": "2.5.5"}
    if role in SCIPY_ROLES:
        expected["scipy"] = "1.18.1"
    need(frame["versions"] == expected and type(frame["native_import_ns"]) is int
         and 0 < frame["native_import_ns"] <= frame["bootstrap_ns"], "native identity or clock")
    blas = frame["blas_threads"]
    need(type(blas) is dict and len(blas) == len(expected) and all(
        re.fullmatch(r"libscipy_openblas(?:64_)?[-\w.]*\.so(?:\.[\d.]+)?", k)
        and type(v) is int and v == 1 for k, v in blas.items()), "native thread query")


def host():
    os_info = platform.freedesktop_os_release()
    return {"distribution": os_info.get("PRETTY_NAME"), "kernel": platform.release(), "machine": platform.machine(),
            "libc": list(platform.libc_ver()), "python": platform.python_version()}


def child_env():
    env = {"PATH": os.defpath, "LC_ALL": "C", "OPENBLAS_NUM_THREADS": "1", "OPENBLAS_DEFAULT_NUM_THREADS": "1",
           "OMP_NUM_THREADS": "1", "GOTO_NUM_THREADS": "1"}
    lib, name = sysconfig.get_config_var("LIBDIR"), sysconfig.get_config_var("LDLIBRARY")
    if lib and name and Path(lib).is_absolute() and (Path(lib)/name).is_file():
        env["LD_LIBRARY_PATH"] = lib
    return env


def _supervise(python, role, raw, caps, directory, cancel=None):
    binding = digest(raw)
    started = time.monotonic_ns()
    deadline = started + caps["wall_ms"] * 1_000_000
    command = ["/usr/bin/prlimit", f"--as={MEMORY}:{MEMORY}", f"--cpu={caps['cpu']}:{caps['cpu']}",
               f"--fsize={FILE}:{FILE}", "--core=0:0", "--", python, "-I", "-B", str(CHILD), role, str(os.getpid())]
    proc = subprocess.Popen(command, cwd=directory, env=child_env(), stdin=subprocess.PIPE, bufsize=0,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, close_fds=True)
    record = {"operation": role, "request_sha256": binding, "limits": caps, "ready": None,
              "bound_sha256": None, "rhs_observation": None, "terminal": None, "code": "BOOTSTRAP_FAILURE"}
    if role in ("cancel_unequal", "cancel_layered"):
        record["frames"] = []
    pipes = {"stdout": 0, "stderr": 0}
    fragments = bytearray()
    count = 0
    sampled_threads = 0
    sampled_after_bind = 0
    ready_at = None
    code = None
    try:
        with selectors.DefaultSelector() as selector:
            for name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
                selector.register(pipe.fileno(), selectors.EVENT_READ, name)
            while not code:
                now = time.monotonic_ns()
                if cancel is not None and cancel.is_set():
                    code = "CANCELLED"
                    break
                if now >= deadline:
                    code = "DEADLINE"
                    break
                try:
                    sampled = len(os.listdir(f"/proc/{proc.pid}/task"))
                    sampled_threads = max(sampled_threads, sampled)
                    if record["bound_sha256"]:
                        sampled_after_bind = max(sampled_after_bind, sampled)
                except FileNotFoundError:
                    pass
                # WNOWAIT keeps a finished leader's process ID reserved until group cleanup.
                if not selector.get_map():
                    if os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None:
                        break
                    time.sleep(0.001)
                    continue
                for key, _ in selector.select(min((deadline - now) / 1e9, 0.01)):
                    name = key.data
                    chunk = os.read(key.fd, min(16384, caps[name] - pipes[name] + 1))
                    if not chunk:
                        selector.unregister(key.fd)
                        continue
                    pipes[name] += len(chunk)
                    if pipes[name] > caps[name]:
                        code = "OUTPUT_LIMIT" if name == "stdout" else "DIAGNOSTIC_LIMIT"
                        break
                    if name == "stderr":
                        continue
                    fragments.extend(chunk)
                    while b"\n" in fragments and not code:
                        end = fragments.index(10)
                        encoded = bytes(fragments[:end])
                        frame = decode(encoded)
                        if role in ("cancel_unequal", "cancel_layered") or role in RESULT_LIMITS:
                            need(canonical(frame) == encoded, "noncanonical worker frame")
                        if role in ("cancel_unequal", "cancel_layered"):
                            record["frames"].append(frame)
                        del fragments[:end+1]
                        count += 1
                        if count == 1:
                            check_ready(frame, role, caps)
                            record["ready"] = frame
                            ready_at = time.monotonic_ns()
                            if ready_at >= deadline:
                                code = "DEADLINE"
                                break
                            need(proc.stdin.write(raw) == len(raw), "incomplete request transfer")
                            proc.stdin.close()
                        elif count == 2 and frame == {"frame": "BOUND", "request_sha256": binding}:
                            record["bound_sha256"] = binding
                            if role == "cancel":
                                code = "CANCELLED"
                        elif count == 2 and frame == {"frame": "REJECT", "request_sha256": binding, "code": EXPECTED.get(role)}:
                            record["terminal"] = frame
                        elif count == 3 and role in THERMAL_CHECKPOINT and frame.get("frame") == THERMAL_CHECKPOINT[role]:
                            need(record["bound_sha256"] == binding and set(frame) == {"frame", "observation"},
                                 "thermal checkpoint frame")
                            if role in ("cancel_unequal", "cancel_layered"):
                                record["step_observation_elapsed_ns"] = time.monotonic_ns() - started
                            check_thermal_step(role, frame["observation"])
                            record["step_observation"] = frame["observation"]
                            code = "CANCELLED"
                        elif count == 3 and role == "cancel_evolution" and frame == {"frame": "RHS", "observation": [0.0, 1.0, -1.0]}:
                            record["rhs_observation"] = frame["observation"]
                            code = "CANCELLED"
                        elif count == 3 and record["bound_sha256"] == binding and frame.get("frame") == "RESULT":
                            record["terminal"] = frame
                        else:
                            raise ValueError("UNEXPECTED_FRAME")
    except (TypeError, KeyError, ValueError, OSError, RecursionError):
        code = "PROTOCOL_ERROR"
    finally:
        cleanup = time.monotonic_ns()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        _, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
        if role in ("cancel_unequal", "cancel_layered"):
            # The child is reaped. Count any trailing diagnostic or result bytes it wrote
            # before the kill, even if the selector had returned only the step frame.
            for name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
                pipes[name] += len(pipe.read(max(0, caps[name] + 1 - pipes[name])))
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            pipe.close()
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            gone = True
        else:
            gone = False
        end = time.monotonic_ns()
    if code is None:
        if proc.returncode != 0:
            code = "CPU_LIMIT" if role == "cpu" and proc.returncode == -signal.SIGKILL else "CHILD_EXIT"
        elif fragments or pipes["stderr"] or record["terminal"] is None:
            code = "PROTOCOL_ERROR"
        else:
            code = record["terminal"].get("code", "OK")
    record.update(code=code, usage={"exit": proc.returncode, "wall_ns": end - started,
                  "launch_to_checked_ready_ns": ready_at - started if ready_at else None,
                  "exchange_ns": cleanup - ready_at if ready_at else None, "cleanup_ns": end - cleanup,
                  "peak_rss_bytes": usage.ru_maxrss * 1024, "cpu_user_s": usage.ru_utime,
                  "cpu_system_s": usage.ru_stime, "stdout_bytes": pipes["stdout"], "stderr_bytes": pipes["stderr"],
                  "sampled_peak_threads": sampled_threads, "sampled_after_bind_peak_threads": sampled_after_bind,
                  "process_group_absent": gone, "pipes_closed": all(p.closed for p in (proc.stdin, proc.stdout, proc.stderr))})
    return record


def check_thermal_step(role, observation):
    """Check the completed CN step and its physical temperature using the independent oracle."""
    if role == "cancel_layered":
        from tools.verify_layered_thermal import check_cancel_sample
    elif role == "cancel_unequal":
        from tools.verify_unequal_diffusivity import check_cancel_sample
    elif role == "cancel_interface":
        from tools.verify_thermal_interface import check_cancel_sample
    else:
        from tools.verify_asymmetric_rod import check_cancel_sample
    check_cancel_sample(observation)


def check_step_cancellation(row, binding, caps):
    """Verify observed frame order, exact channel use and the pre-deadline cancellation."""
    usage = row["usage"]
    ready = usage["launch_to_checked_ready_ns"]
    exchange = usage["exchange_ns"]
    ack = row.get("step_observation_elapsed_ns")
    need(all(type(ns) is int for ns in (ready, ack, exchange, usage["cleanup_ns"], usage["wall_ns"]))
         and 0 < ready < ack <= ready + exchange < caps["wall_ms"] * 1_000_000,
         "thermal step acknowledgement or cancellation deadline")
    frames = [row["ready"], {"frame": "BOUND", "request_sha256": binding},
              {"frame": THERMAL_CHECKPOINT[row["operation"]], "observation": row["step_observation"]}]
    wire = sum(len(canonical(frame)) + 1 for frame in frames)
    need(canonical(row.get("frames")) == canonical(frames), "thermal control frame sequence")
    need(usage["stdout_bytes"] == wire <= caps["stdout"] and usage["stderr_bytes"] == 0,
         "thermal control channel bytes")


def check_case(row, role, result=None):
    """Recompute request/response digests, readbacks, resource and expected failure invariants."""
    caps = ceilings(role)
    need(row["operation"] == role and canonical(row["limits"]) == canonical(caps), "policy")
    binding = digest(request(role))
    need(row["request_sha256"] == binding and row["code"] == EXPECTED.get(role, "OK"), "operation outcome")
    check_ready(row["ready"], role, caps)
    u = row["usage"]
    need(u["process_group_absent"] is True and u["pipes_closed"] is True and
         u["sampled_peak_threads"] == 1 and u["sampled_after_bind_peak_threads"] in (0, 1), "process control")
    need(isinstance(u["wall_ns"], int) and u["wall_ns"] > 0 and
         0 < u["launch_to_checked_ready_ns"] <= u["wall_ns"] and u["cleanup_ns"] >= 0 and
         u["exchange_ns"] >= 0 and u["launch_to_checked_ready_ns"] + u["exchange_ns"] + u["cleanup_ns"] == u["wall_ns"]
         and 0 < u["peak_rss_bytes"] <= MEMORY and u["cpu_user_s"] >= 0 and u["cpu_system_s"] >= 0,
         "resource measurements")
    need(0 < u["stdout_bytes"] <= caps["stdout"]+1 and 0 <= u["stderr_bytes"] <= caps["stderr"]+1, "channel count")
    if role in RESULT_LIMITS or role in ("cancel_unequal", "cancel_layered"):
        integer_fields = ("wall_ns", "launch_to_checked_ready_ns", "exchange_ns", "cleanup_ns", "exit",
                          "peak_rss_bytes", "stdout_bytes", "stderr_bytes", "sampled_peak_threads",
                          "sampled_after_bind_peak_threads")
        cpu_times = (u["cpu_user_s"], u["cpu_system_s"])
        need(all(type(u[name]) is int for name in integer_fields)
             and all(type(t) in (float, int) and math.isfinite(t) and t >= 0 for t in cpu_times)
             and sum(cpu_times) <= caps["cpu"], "registered resource measurements")
    rejected = role in ("malformed", "unsupported", "oversized")
    need(row["rhs_observation"] == ([0.0, 1.0, -1.0] if role == "cancel_evolution" else None), "numerical cancellation acknowledgement")
    if role in ("cancel_unequal", "cancel_layered"):
        check_step_cancellation(row, binding, caps)
    else:
        need("step_observation_elapsed_ns" not in row, "unexpected thermal acknowledgement time")
    if role in THERMAL_CHECKPOINT:
        check_thermal_step(role, row["step_observation"])
    else:
        need("step_observation" not in row, "unexpected spatial checkpoint")
    need(row["bound_sha256"] == (None if rejected else binding), "worker input binding")
    frame = row["terminal"]
    if role in ("cpu", "stdout", "stderr", "wait", "cancel", "cancel_evolution", *THERMAL_CHECKPOINT):
        need(frame is None and u["exit"] == -signal.SIGKILL, "negative lifecycle")
        if role == "wait":
            need(u["wall_ns"] >= caps["wall_ms"]*1_000_000, "premature deadline")
        if role == "cpu":
            need(u["cpu_user_s"] + u["cpu_system_s"] >= 0.9 * caps["cpu"], "CPU limit evidence")
        if role == "stdout":
            need(u["stdout_bytes"] == caps["stdout"]+1, "stdout ceiling evidence")
        if role == "stderr":
            need(u["stderr_bytes"] == caps["stderr"]+1, "stderr ceiling evidence")
        return
    need(u["exit"] == 0 and u["stderr_bytes"] == 0 and u["wall_ns"] - u["cleanup_ns"] < caps["wall_ms"]*1_000_000,
         "completed within deadline")
    if rejected:
        need(frame == {"frame": "REJECT", "code": EXPECTED[role], "request_sha256": binding}, "worker rejection")
        return
    if role in TARGETS:
        need("result" not in frame and type(result) is dict and result.get("status") == "PASS", "scientific fixture outcome")
    else:
        result = frame["result"]
        expected = {"file": {"bytes": FILE, "overflow_errno": errno.EFBIG, "observed_file_size": FILE},
                    "memory": {"allocation": "MEMORY_LIMIT"}, "traits": {"fixture": "COMPLETE"}}
        need(result == expected[role], "probe evidence")
    raw = canonical(result)
    if role in RESULT_LIMITS:
        from asc.registered_results import check_result_shape, decode_result
        decoded = decode_result(raw, RESULT_LIMITS[role])
        if role in LAYERED_OPERATIONS:
            from tools.verify_layered_thermal import verify as verify_layered
            verify_layered(decoded, role)
        elif role in ELLIPTICAL_OPERATIONS:
            from tools.verify_elliptical_conditioning import verify as verify_elliptical
            verify_elliptical(decoded, role)
        else:
            check_result_shape(decoded, role)
        need(set(frame) == {"frame", "request_sha256", "result_sha256", "result_bytes", "compute_verify_ns",
                            "serialize_digest_ns", "blas_threads", "linux_threads"}, "scientific frame fields")
    if role in TARGETS:
        bound = {"frame": "BOUND", "request_sha256": binding}
        wire = (row["ready"], bound, {**frame, "result": result})
        wire_bytes = sum(len(canonical(item)) + 1 for item in wire)
        need(u["stdout_bytes"] == wire_bytes <= caps["stdout"], "complete scientific wire size")
    need(frame["frame"] == "RESULT" and frame["request_sha256"] == binding and
         frame["result_sha256"] == digest(raw) and frame["result_bytes"] == len(raw)
         and 0 <= frame["compute_verify_ns"] <= u["exchange_ns"] and
         0 < frame["serialize_digest_ns"] <= u["exchange_ns"] and
         frame["linux_threads"] == 1 and
         canonical(frame["blas_threads"]) == canonical(row["ready"]["blas_threads"]), "terminal binding or measurements")


def verify(report, revision=None):
    """Offline envelope checks. Direct process observation and mathematics have separate evidence."""
    op = report["operation"]
    schema = report["schema"]
    need(op in SCHEMA_OPERATIONS.get(schema, ()) and report["admission"] == "HOLD"
         and report["status"] == "PASS" and report["execution_authenticity"] == "UNKNOWN", "envelope")
    identity = report["source"]
    sha = identity["revision"]
    need(type(sha) is str and re.fullmatch("[a-f0-9]{40}", sha) and
         git("rev-parse", sha+"^{tree}") == identity["tree"], "producer tree")
    if revision is not None:
        if schema == LEGACY_ENVELOPE:
            need(not git("ls-tree", "--name-only", sha, "--", "trials/spatial_operations.py"), "legacy producer")
        if schema == SPATIAL_ENVELOPE:
            need(not git("ls-tree", "--name-only", sha, "--", "trials/interface_operations.py"), "spatial producer")
        if schema == INTERFACE_ENVELOPE:
            need(not git("ls-tree", "--name-only", sha, "--", "trials/r38_operations.py"), "interface producer")
        if schema == R38_ENVELOPE:
            need(not git("ls-tree", "--name-only", sha, "--", "trials/unequal_copula_operations.py"), "R38 producer")
        if schema == R39_ENVELOPE:
            need(not git("ls-tree", "--name-only", sha, "--", "trials/layered_elliptical_operations.py"), "R39 producer")
        need(revision == sha and identity["clean"] is True and source_matches(sha, identity["sha256"], input_paths(op, schema)),
             "producer revision/clean source closure")
    if op in CONTROL_SUITES:
        sequence = CONTROL_SUITES[op]
        need(report["process"] is None and report["result"]["status"] == "PASS" and
             len(report["result"]["cases"]) == len(sequence), "control suite")
        for row, role in zip(report["result"]["cases"], sequence, strict=True):
            check_case(row, role)
    else:
        check_case(report["process"], op, report["result"])
    need(report["result_sha256"] == digest(canonical(report["result"])), "outer result binding")


def run(python, operation, cancel=None):
    if (operation not in OPERATIONS or sys.platform != "linux" or platform.machine() != "x86_64"
            or platform.python_version() != "3.14.10" or sysconfig.get_config_var("Py_GIL_DISABLED")):
        raise ValueError("UNSUPPORTED_PROFILE")
    # Resolve relative paths without following the venv's interpreter symlink.
    python = os.path.abspath(python)
    if operation in (*LAYERED_OPERATIONS, "layered_controls", *ELLIPTICAL_OPERATIONS):
        from tools.check_r40_registration import check
        audit = check(git("rev-parse", "HEAD"), operation)
        identity = {"revision": audit["revision"], "tree": audit["tree"], "sha256": audit["sha256"], "clean": True}
    else:
        identity = source(operation)
    if operation in (*LAYERED_OPERATIONS, "layered_controls"):
        from trials.layered_thermal import validate_case
        validate_case("layered_space_1" if operation == "layered_controls" else operation)
    if operation in UNEQUAL_OPERATIONS or operation == "unequal_controls":
        from trials.unequal_diffusivity import validate_case
        validate_case("unequal_space_1" if operation == "unequal_controls" else operation)
    rows = []
    for role in CONTROL_SUITES.get(operation, (operation,)):
        with tempfile.TemporaryDirectory(prefix="asc-native-") as work:
            (Path(work)/"read-canary").write_bytes(b"ASC PUBLIC SYNTHETIC\n")
            rows.append(_supervise(python, role, request(role), ceilings(role), work, cancel))
        if cancel is not None and cancel.is_set():
            break
    if operation in CONTROL_SUITES:
        result, proc = {"status": "PASS", "cases": rows}, None
    else:
        proc = rows[0]
        result = (proc["terminal"] or {}).pop("result", None)
    report = {"schema": ENVELOPE, "status": "PASS", "operation": operation, "source": identity, "platform": host(),
              "admission": "HOLD", "execution_authenticity": "UNKNOWN", "process": proc, "result": result,
              "result_sha256": digest(canonical(result))}
    try:
        verify(report)
        need(len(canonical(report)) + 1 <= 3 * OUTPUT, "envelope size")
    except (ValueError, TypeError, KeyError) as exc:
        report.update(status="FAIL", failure=str(exc)[:96])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--python", type=Path)
    parser.add_argument("--operation", choices=OPERATIONS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.verify:
            need(not (args.output or args.python or args.operation), "incompatible arguments")
            with args.verify.open("rb") as stream:
                data = stream.read(3*OUTPUT + 1)
            need(len(data) <= 3*OUTPUT, "envelope size")
            report = decode(data)
            if report.get("schema") == ENVELOPE:
                need(args.revision is not None, "v6 replay requires independent producer revision")
            if report.get("schema") in (R39_ENVELOPE, ENVELOPE):
                need(data == canonical(report) + b"\n", "noncanonical native envelope")
            verify(report, args.revision)
            print('{"status":"VERIFIED","execution_authenticity":"UNKNOWN"}')
            return 0
        need(args.output and args.python and args.operation and not args.revision, "measurement requires python, operation and output")
        need(not args.output.exists(), "evidence destination already exists")
        report = run(args.python, args.operation)
        with args.output.open("xb") as out:
            out.write(canonical(report) + b"\n")
        print(canonical({"status": report["status"], "operation": args.operation, "revision": report["source"]["revision"]}).decode())
        return 0 if report["status"] == "PASS" else 1
    except (ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc)[:150], file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
