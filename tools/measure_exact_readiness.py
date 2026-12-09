"""Observe the three-second exact-worker cancellation fixture without changing the worker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from asc import dev_worker
from asc.contracts import require
from tools.numerical_cycle import git, read
from tools.run_worker_examples import cleanup_observations
from tools.verify_research_reuse import _source_hashes, _worker_measurements
from tools.worker_cancellation import cancel_wait_probe

SOURCES = (*dev_worker._BASE_SOURCES, "tools/measure_exact_readiness.py", "tools/worker_cancellation.py",
           "tools/run_worker_examples.py", "tools/verify_research_reuse.py", "tools/numerical_cycle.py",
           "tools/check_runtime.py", "tools/resume.py", "tools/run_arithmetic_examples.py", "tools/validate_state.py",
           "asc/dev_definite_integral.py", "asc/dev_matrix.py", "asc/dev_matrix_check.py", "asc/dev_polynomial.py",
           "asc/developer_acceptance.py", "asc/local.py", "asc/local_kernel.py", "asc/numerical_arrays.py",
           "asc/reference_acceptance.py", "asc/reference_artifacts.py", "asc/references.py", "asc/verification.py",
           "trials/interface_operations.py", "trials/spatial_operations.py", "trials/r38_operations.py",
           "trials/unequal_copula_operations.py", "trials/layered_elliptical_operations.py",
           "state/component_registration_r40.json")
SCHEMA = "ASC-EXACT-READINESS-1"
REQUEST = {"schema_version": "0.1", "request_id": "worker-oracle-01", "capability_id": "math.rational.add",
           "capability_revision": "1", "arguments": {
               "a": {"type": "rational", "numerator": "1", "denominator": "7"},
               "b": {"type": "rational", "numerator": "-2", "denominator": "5"}},
           "precision": {"mode": "exact"}, "assumptions": ["synthetic dimensionless operands"],
           "limits": {"wall_time_ms": 3000, "memory_bytes": 128 * 1024 * 1024}}
PAYLOAD = json.dumps(REQUEST, separators=(",", ":")).encode("ascii")
MAX_SAMPLES = 130
INTEGER_METRICS = {"Threads", "NoNewPrivs", "Seccomp", "Seccomp_filters", "rchar", "wchar", "syscr", "syscw",
                   "syscall_number", "scheduler_cpu_ns", "runqueue_ns", "block_read_bytes",
                   "minor_faults", "major_faults"}
CLEAN = {"worker_reaped": True, "process_group_absent": True}
EXACT_OUTPUT = {"type": "rational", "numerator": "-9", "denominator": "35"}
READ_TARGETS = {"UNKNOWN", "CPYTHON_EXECUTABLE", "CPYTHON_SHARED_LIBRARY", "RESOURCE_LAUNCHER",
                "STDLIB_MATH", "STDLIB_FRACTIONS"}
READ_TARGETS.update("SOURCE_" + name.lstrip(".").upper().replace(".", "_").replace("/", "_").replace("-", "_")
                    for name in dev_worker._BASE_SOURCES)


def observe(pid):
    """Sample bounded procfs counters for this exact child, exporting only fixed labels and counts."""
    observation = dev_worker._bootstrap_readback(pid)
    root = Path("/proc") / str(pid)
    try:
        cpu, queue, _ = map(int, (root / "schedstat").read_text().split())
        observation.update(scheduler_cpu_ns=cpu, runqueue_ns=queue)
        for line in (root / "io").read_text().splitlines():
            key, _, value = line.partition(":")
            if key == "read_bytes":
                observation["block_read_bytes"] = int(value)
    except (OSError, ValueError):
        pass  # Missing kernel counters remain absent.
    try:
        # /proc/PID/stat fields 10 and 12 are minflt and majflt; comm may contain spaces.
        fields = (root / "stat").read_text().rsplit(")", 1)[1].split()
        observation.update(minor_faults=int(fields[7]), major_faults=int(fields[9]))
    except (OSError, ValueError, IndexError):
        pass
    return observation


def measure_pair():
    """Observe one real cancellation and fresh recovery under the original 3000 ms request."""
    observed_pid = None
    stopped = threading.Event()
    snapshots = []
    sampler_failed = threading.Event()
    launch_offset = ack_offset = request_offset = None

    def sample():
        while not stopped.is_set() and len(snapshots) < MAX_SAMPLES:
            if observed_pid is not None:
                try:
                    metrics = observe(observed_pid)
                except (OSError, ValueError):
                    sampler_failed.set()
                    return
                if metrics:
                    snapshots.append((time.monotonic_ns() - start, metrics))
            stopped.wait(0.025)

    def launched(pid):
        nonlocal observed_pid, launch_offset
        launch_offset = time.monotonic_ns() - start
        observed_pid = pid

    def acknowledged():
        nonlocal ack_offset
        ack_offset = time.monotonic_ns() - start
        stopped.set()

    def requesting():
        nonlocal request_offset
        request_offset = time.monotonic_ns() - start

    start = time.monotonic_ns()
    sampler = threading.Thread(target=sample, name="asc-readiness-sampler")
    sampler.start()
    probe_error = None
    try:
        cancelled, ack, requested = cancel_wait_probe(PAYLOAD, on_acknowledged=acknowledged, on_launch=launched,
                                                      on_requested=requesting)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        probe_error = type(exc).__name__
        cancelled, ack, requested = {}, False, False
    finally:
        stopped.set()
        sampler.join()
    elapsed = time.monotonic_ns() - start
    pid = cancelled.get("usage", {}).get("worker_pid")
    snapshots = [{"elapsed_ns": offset, "metrics": values} for offset, values in snapshots
                 if ack_offset is None or offset <= ack_offset]
    cleanup = cleanup_observations(observed_pid)
    trial = {"cancelled": cancelled, "launch_pid": observed_pid, "launch_elapsed_ns": launch_offset,
             "cancel_request_elapsed_ns": request_offset, "cleanup_checked_elapsed_ns": time.monotonic_ns() - start,
             "acknowledged": ack,
             "requested": requested, "ack_elapsed_ns": ack_offset, "cancel_elapsed_ns": elapsed,
             "pre_ack_samples": snapshots, "cancel_cleanup": cleanup, "recovery": None,
             "recovery_elapsed_ns": None, "recovery_cleanup": None}
    if probe_error:
        return {**trial, "stop_disposition": "HOLD_OBSERVER_EXCEPTION", "error_type": probe_error}
    if type(pid) is not int or pid <= 0 or pid != observed_pid:
        return {**trial, "stop_disposition": "HOLD_PROCESS_IDENTITY"}
    if cleanup != CLEAN:
        return {**trial, "stop_disposition": "HOLD_CLEANUP_FAILURE"}
    if cancelled.get("output") is not None:
        return {**trial, "stop_disposition": "HOLD_UNEXPECTED_OUTPUT"}
    if sampler_failed.is_set():
        return {**trial, "stop_disposition": "HOLD_INSTRUMENTATION"}
    if snapshots:
        try:
            check_samples(snapshots, launch_offset, ack_offset if ack else elapsed)
        except (ValueError, KeyError, TypeError):
            # Retain only the public shape. A malformed label can contain a private path.
            return {**trial, "pre_ack_samples": [], "rejected_sample_count": len(snapshots),
                    "stop_disposition": "HOLD_INSTRUMENTATION"}
    start = time.monotonic_ns()
    try:
        fresh = dev_worker.run_trusted(PAYLOAD)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
        return {**trial, "stop_disposition": "HOLD_RECOVERY_OBSERVER", "error_type": type(exc).__name__}
    recovery_elapsed = time.monotonic_ns() - start
    fresh_pid = fresh.get("usage", {}).get("worker_pid")
    trial.update(recovery=fresh, recovery_elapsed_ns=recovery_elapsed, recovery_cleanup=cleanup_observations(fresh_pid))
    if type(fresh_pid) is not int or fresh_pid <= 0 or fresh_pid == pid:
        trial["stop_disposition"] = "HOLD_PROCESS_IDENTITY"
    elif trial["recovery_cleanup"] != CLEAN:
        trial["stop_disposition"] = "HOLD_CLEANUP_FAILURE"
    elif fresh.get("status") != "SUCCESS" or fresh.get("output") != EXACT_OUTPUT:
        trial["stop_disposition"] = "HOLD_UNEXPECTED_OUTPUT"
    return trial


def measure_block():
    """Retain original pairs and stop scheduling after a safety or identity failure."""
    rows = []
    for _ in range(3):
        try:
            trial = measure_pair()
        except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
            # No unsafe path or exception message is exported.
            trial = {"stop_disposition": "HOLD_OBSERVER_EXCEPTION", "error_type": type(exc).__name__}
        rows.append(trial)
        if "stop_disposition" in trial:
            break
    return rows


def check_samples(rows, launched, ack_elapsed):
    """Verify that ordered observations precede acknowledgement and use only the public measurement schema."""
    require(type(rows) is list and 0 < len(rows) <= MAX_SAMPLES, "missing or excessive pre-ack samples")
    previous = launched
    for row in rows:
        current = row["elapsed_ns"]
        require(type(current) is int and previous < current <= ack_elapsed, "pre-ack sample timestamp")
        previous = current
        metrics = row["metrics"]
        require(type(metrics) is dict and bool(metrics) and metrics.keys() <=
                INTEGER_METRICS | {"State", "read_target", "wait_class"}, "kernel metric fields")
        for key in metrics.keys() & INTEGER_METRICS:
            require(type(metrics[key]) is int and metrics[key] >= (-1 if key == "syscall_number" else 0),
                    "kernel metric type")
        require(metrics.get("State", "R") in ("R", "S", "D", "T", "t", "Z", "X", "I")
                and metrics.get("read_target", "UNKNOWN") in READ_TARGETS
                and ("read_target" not in metrics or metrics.get("syscall_number") == 0)
                and metrics.get("wait_class", "wait") in
                    ("pipe", "futex", "nanosleep", "ep_poll", "filemap", "page", "wait", "schedule"),
                "unrecognized public kernel observation")


def verify(report, revision):
    """Replay three cancellation, recovery and scheduler sampling records at the clean producer."""
    require(report["schema"] == SCHEMA and report["status"] == "PASS" and report["delay_cause"] == "UNKNOWN"
            and report["execution_authenticity"] == "UNKNOWN" and report["revision"] == revision == git("rev-parse", "HEAD")
            and not git("status", "--porcelain", "--", *SOURCES) and report["source_sha256"] == _source_hashes(SOURCES)
            and report["request_ascii"] == PAYLOAD.decode() and len(report["trials"]) == 3, "readiness scope/source")
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    used = set()
    for trial in report["trials"]:
        require("stop_disposition" not in trial, "readiness block stopped")
        c, r = trial["cancelled"], trial["recovery"]
        if "launch_pid" in trial:
            require(type(trial["launch_pid"]) is int and trial["launch_pid"] == c["usage"]["worker_pid"],
                    "observed launch identity")
            require(type(trial.get("cancel_request_elapsed_ns")) is int
                    and type(trial.get("cleanup_checked_elapsed_ns")) is int
                    and trial["ack_elapsed_ns"] <= trial["cancel_request_elapsed_ns"] <= trial["cancel_elapsed_ns"]
                    <= trial["cleanup_checked_elapsed_ns"], "observed cancellation/cleanup timing")
        require(trial["cancel_cleanup"] == CLEAN == trial["recovery_cleanup"]
                and trial["acknowledged"] is True and trial["requested"] is True
                and 0 < trial["launch_elapsed_ns"] < trial["ack_elapsed_ns"] <= trial["cancel_elapsed_ns"]
                and trial["ack_elapsed_ns"] - trial["launch_elapsed_ns"] < 3_000_000_000,
                "acknowledgement, three-second deadline or cleanup")
        check_samples(trial["pre_ack_samples"], trial["launch_elapsed_ns"], trial["ack_elapsed_ns"])
        _worker_measurements(r, REQUEST, trial["recovery_elapsed_ns"], report["kernel"], _source_hashes(dev_worker._BASE_SOURCES))
        for row in (c, r):
            require(row["schema_version"] == "ASC-DEV-WORKER-1" and row["scope"] == "TRUSTED_DEVELOPMENT"
                    and row["request_sha256"] == digest and row["request_id"] == REQUEST["request_id"]
                    and row["capability_id"] == REQUEST["capability_id"] and row["capability_revision"] == "1",
                    "exact input identity")
            identity = (row["usage"]["worker_pid"], row["usage"]["wall_ns"])
            require(identity not in used, "repeated process measurement")
            used.add(identity)
        require(c["status"] == c["code"] == "CANCELLED" and c["kind"] == "CONTROL_PROBE" and c["probe"] == "timeout"
                and c["output"] is None and c["worker_request_sha256"] is None
                and c["identity"] == r["identity"] and c["controls"] == r["controls"] and c["limits"] == r["limits"]
                and c["usage"]["exit_code"] == -9 and c["usage"]["stderr_bytes"] == 0
                and 0 < c["usage"]["wall_ns"] <= trial["cancel_elapsed_ns"]
                and 0 < c["usage"]["stdout_bytes"] <= c["limits"]["result_bytes"], "cancellation readback")
        require(r["status"] == "SUCCESS" and r["code"] is None and r["kind"] == "ARITHMETIC" and r["probe"] is None
                and r["worker_request_sha256"] == digest and r["checks"]["mathematical"] == "PASS"
                and r["output"] == EXACT_OUTPUT, "fresh exact result")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--revision")
    args = parser.parse_args()
    if args.verify:
        verify(read(args.verify), args.revision)
        return
    require(not args.revision and not args.output.exists() and sys.platform == "linux" and platform.machine() == "x86_64",
            "clean Linux output required")
    revision = git("rev-parse", "HEAD")
    report = {"schema": SCHEMA, "status": "PASS", "revision": revision, "source_sha256": _source_hashes(SOURCES),
              "request_ascii": PAYLOAD.decode(), "kernel": os.uname().release, "delay_cause": "UNKNOWN",
              "execution_authenticity": "UNKNOWN", "trials": measure_block()}
    try:
        verify(report, revision)
    except (ValueError, KeyError, TypeError) as exc:
        report.update(status="FAIL", failure=str(exc)[:120])
    with args.output.open("x", encoding="ascii") as stream:
        json.dump(report, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
    print(json.dumps({"status": report["status"], "trial_count": len(report["trials"])}))
    raise SystemExit(report["status"] != "PASS")


if __name__ == "__main__":
    main()
