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
           "tools/run_worker_examples.py", "tools/verify_research_reuse.py", "tools/numerical_cycle.py")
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
                   "syscall_number", "scheduler_cpu_ns", "runqueue_ns", "block_read_bytes"}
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
    return observation


def measure_pair():
    """Observe one real cancellation and fresh recovery under the original 3000 ms request."""
    observed_pid = None
    stopped = threading.Event()
    snapshots = []
    launch_offset = ack_offset = None

    def sample():
        while not stopped.is_set() and len(snapshots) < MAX_SAMPLES:
            if observed_pid is not None:
                metrics = observe(observed_pid)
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

    start = time.monotonic_ns()
    sampler = threading.Thread(target=sample, name="asc-readiness-sampler")
    sampler.start()
    try:
        cancelled, ack, requested = cancel_wait_probe(PAYLOAD, on_acknowledged=acknowledged, on_launch=launched)
    finally:
        stopped.set()
        sampler.join()
    elapsed = time.monotonic_ns() - start
    pid = cancelled["usage"]["worker_pid"]
    snapshots = [{"elapsed_ns": offset, "metrics": values} for offset, values in snapshots
                 if observed_pid == pid and (ack_offset is None or offset <= ack_offset)]
    cleanup = cleanup_observations(pid)
    start = time.monotonic_ns()
    fresh = dev_worker.run_trusted(PAYLOAD)
    recovery_elapsed = time.monotonic_ns() - start
    return {"cancelled": cancelled, "launch_elapsed_ns": launch_offset, "acknowledged": ack, "requested": requested, "ack_elapsed_ns": ack_offset,
            "cancel_elapsed_ns": elapsed, "pre_ack_samples": snapshots, "cancel_cleanup": cleanup,
            "recovery": fresh, "recovery_elapsed_ns": recovery_elapsed,
            "recovery_cleanup": cleanup_observations(fresh["usage"]["worker_pid"])}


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
    clean = {"worker_reaped": True, "process_group_absent": True}
    used = set()
    for trial in report["trials"]:
        c, r = trial["cancelled"], trial["recovery"]
        require(trial["cancel_cleanup"] == clean == trial["recovery_cleanup"]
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
                and r["output"] == {"type": "rational", "numerator": "-9", "denominator": "35"}, "fresh exact result")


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
              "execution_authenticity": "UNKNOWN", "trials": [measure_pair() for _ in range(3)]}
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
