"""One registered Linux diagnostic. Only the parent is instrumented, never the worker."""
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import threading
import time
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs/r43-readiness-registration.json"
ORDER = ("ON", "OFF", "OFF", "ON") * 3
REQUEST = "5025ed2391871924d2c666d7b8837786ee844751e45b545df4c9b4a254625582"
now = time.monotonic_ns
cpu = time.process_time_ns


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def emit(name, value):
    """Flush each bounded record before another worker is scheduled."""
    raw = (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    require(len(raw) <= 512 * 1024, "record budget")
    packed = zlib.compress(raw, 9)
    print("ASC_R43_READY_FILE", name, len(raw), len(packed), digest(raw), digest(packed))
    for offset in range(0, len(packed), 2048):
        chunk = base64.b64encode(packed[offset:offset + 2048]).decode("ascii")
        print("ASC_R43_READY_PART", name, offset // 2048, chunk)
    sys.stdout.flush()


def pressure():
    values = {}
    for name in ("pressure/cpu", "pressure/io", "pressure/memory", "loadavg"):
        try:
            with (Path("/proc") / name).open(encoding="ascii") as stream:
                text = stream.read(384)
            values[name] = text.split()[:3] if name == "loadavg" else text.splitlines()
        except OSError:
            values[name] = None
    return values


def child_totals():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {key: getattr(usage, key) for key in
            ("ru_minflt", "ru_majflt", "ru_inblock", "ru_oublock", "ru_nvcsw", "ru_nivcsw")}


def observed(row, worker, probe):
    """Time the original parent calls. Kernel observations are restricted to its own PID."""
    events = row["events_ns"]
    samples = row["samples"] = []
    faults = row["observer_errors"] = []
    launched, stop = threading.Event(), threading.Event()
    clock = row["origin_ns"]
    exchange, identity = worker._exchange, worker.measure_identity

    def mark(name):
        events.setdefault(name, now() - clock)

    def launch(pid):
        mark("launched")
        row["launched_pid"] = pid
        launched.set()

    def acknowledge():
        mark("acknowledged")
        stop.set()

    def sample():
        start = time.thread_time_ns()
        try:
            launched.wait()
            for _ in range(305):
                if stop.is_set():
                    break
                before = now() - clock
                metrics = probe.observe(row["launched_pid"])
                after = now() - clock
                if metrics:
                    probe.check_samples([{"elapsed_ns": after, "metrics": metrics}], events["launched"], after)
                    samples.append({"begin_ns": before, "end_ns": after, "metrics": metrics})
                stop.wait(0.010)
        except Exception as exc:
            faults.append(type(exc).__name__)
        finally:
            row["sampler_cpu_ns"] = time.thread_time_ns() - start

    sampler = threading.Thread(target=sample, name="asc-ready-observer", daemon=True)

    class ParentOS:
        # Delegate system calls unchanged. Only this supervisor module sees the proxy.
        stdout = None
        records = 0

        def __getattr__(self, name):
            return getattr(os, name)

        def read(self, fd, size):
            chunk = os.read(fd, size)
            if fd == self.stdout:
                self.records += chunk.count(b"\n")
                if self.records >= 1:
                    mark("first_record")
                if self.records >= 2:
                    mark("both_records")
            return chunk

        def killpg(self, pid, sig):
            mark("signal_call")
            try:
                return os.killpg(pid, sig)
            finally:
                mark("signal_return")

        def wait4(self, pid, options):
            # Stop PID sampling before the kernel can release that PID for reuse.
            stop.set()
            sampler.join(timeout=0.050)
            if sampler.is_alive():
                faults.append("observer_join")
            mark("wait4_call")
            value = os.wait4(pid, options)
            mark("wait4_return")
            return value

    observer = ParentOS()

    def timing_exchange(proc, payload, deadline, *args, **kwargs):
        mark("exchange_start")
        events["deadline"] = deadline - clock
        events["timer_start"] = events["deadline"] - 3_000_000_000
        observer.stdout = proc.stdout.fileno()
        result = exchange(proc, payload, deadline, *args, **kwargs)
        mark("exchange_end")
        row["exchange_reason"] = result[1]
        return result

    def timing_identity(*args, **kwargs):
        prefix = "post_reap" if "wait4_return" in events else "first"
        mark(prefix + "_identity_start")
        result = identity(*args, **kwargs)
        mark(prefix + "_identity_end")
        return result

    sampler.start()
    try:
        with (patch.object(worker, "os", observer), patch.object(worker, "_exchange", timing_exchange),
              patch.object(worker, "measure_identity", timing_identity)):
            return probe.cancel_wait_probe(probe.PAYLOAD, on_launch=launch, on_acknowledged=acknowledge,
                                           on_requested=lambda: mark("cancel_callback"))
    finally:
        stop.set()
        launched.set()
        sampler.join(timeout=0.050)
        if sampler.is_alive():
            faults.append("observer_alive")


def pair(row, worker, probe, suite):
    """Match the foundation fixture and independently check collection and resource counters."""
    events = row["events_ns"] = {}

    def run(name, call):
        before, start_cpu = child_totals(), cpu()
        events[name + "_start"] = now() - row["origin_ns"]
        try:
            result = call()
        finally:
            events[name + "_return"] = now() - row["origin_ns"]
            row[name + "_parent_cpu_ns"] = cpu() - start_cpu
            row[name + "_rusage"] = {key: x - before[key] for key, x in child_totals().items()}
        if name == "cancel":
            result, row["acknowledged"], row["requested"] = result
        row[name] = result
        usage = result["usage"]
        row[name + "_cleanup"] = probe.cleanup_observations(usage["worker_pid"])
        events[name + "_cleanup"] = now() - row["origin_ns"]
        require(row[name + "_cleanup"] == probe.CLEAN, "cleanup")
        suite.assert_process_group_reaped(result)
        require(result["limits"]["wall_time_ms"] == 3000 and result["limits"]["memory_bytes"] == 134217728
                and result["request_sha256"] == REQUEST and usage["stderr_bytes"] == 0, "limits or request")
        return result

    if row["mode"] == "ON":
        cancel = run("cancel", lambda: observed(row, worker, probe))
    else:
        cancel = run("cancel", lambda: probe.cancel_wait_probe(probe.PAYLOAD))
    require(row["acknowledged"] and row["requested"] and cancel["controls"], "missing acknowledgement or request")
    suite.assert_failure(cancel, "CANCELLED", "CANCELLED")
    require(cancel["worker_request_sha256"] is None and cancel["usage"]["exit_code"] == -9, "cancellation")
    if row["mode"] == "ON":
        require(row["launched_pid"] == cancel["usage"]["worker_pid"] and not row["observer_errors"], "observer")
        require(row["exchange_reason"] == "CANCELLED", "controller")
        order = ("cancel_start", "timer_start", "launched", "exchange_start", "first_record", "both_records",
                 "first_identity_start", "first_identity_end", "acknowledged", "cancel_callback", "exchange_end",
                 "signal_call", "signal_return", "wait4_call", "wait4_return", "post_reap_identity_start",
                 "post_reap_identity_end", "cancel_return", "cancel_cleanup")
        stamps = [events[key] for key in order]
        require(stamps == sorted(stamps), "phase order")
    fresh = run("recovery", lambda: worker.run_trusted(probe.PAYLOAD))
    require(fresh["usage"]["worker_pid"] != cancel["usage"]["worker_pid"] and fresh["usage"]["exit_code"] == 0
            and fresh["identity"] == cancel["identity"] and fresh["controls"] == cancel["controls"]
            and fresh["status"] == "SUCCESS" and fresh["output"] == probe.EXACT_OUTPUT
            and fresh["worker_request_sha256"] == REQUEST and fresh["checks"]["mathematical"] == "PASS", "recovery")


def main():
    start = now()
    env = os.environ
    require(env.get("GITHUB_REPOSITORY") == "drop0ne/atticus-scientific-computing"
            and env.get("GITHUB_EVENT_NAME") == "pull_request" and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and env.get("GITHUB_HEAD_REF") == "asc/construction-r43" and env.get("GITHUB_BASE_REF") == "main"
            and env.get("ASC_HOST") == "github-hosted" and env.get("GITHUB_JOB") == "readiness", "host scope")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    pr = event["pull_request"]
    revision = git("rev-parse", "HEAD")
    require(event["action"] == "opened" and pr["draft"] is True and pr["head"]["repo"]["full_name"] == env["GITHUB_REPOSITORY"]
            and revision == pr["head"]["sha"] == env["ASC_HEAD"] and not git("status", "--porcelain"), "checkout")
    plan = json.loads(PLAN.read_bytes())
    require(tuple(plan["order"]) == ORDER and plan["request_sha256"] == REQUEST, "registration")

    def verify_sources():
        for path, pin in plan["sources_sha256"].items():
            require(digest((ROOT / path).read_bytes()) == pin, "source change")

    verify_sources()
    sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
    from tools import measure_exact_readiness as probe
    from tests.test_dev_worker import LinuxWorkerTests, encode, request, LINUX_X64, PINNED
    from asc import dev_worker as worker

    require(LINUX_X64 and PINNED and sys.version_info[:3] == (3, 14, 10) and sys.flags.isolated
            and sys.dont_write_bytecode and worker.LAUNCHER == "/usr/bin/prlimit", "runtime")
    require(encode(request()) == probe.PAYLOAD and digest(probe.PAYLOAD) == REQUEST, "fixture")
    emit("context", dict(revision=revision, tree=git("rev-parse", "HEAD^{tree}"), run_id=env["GITHUB_RUN_ID"],
                         attempt=env["GITHUB_RUN_ATTEMPT"], event=env["GITHUB_EVENT_NAME"], pr=pr["number"],
                         job=env["GITHUB_JOB"], image=env.get("ImageOS"), build=env.get("ImageVersion"),
                         os=platform.freedesktop_os_release(), kernel=platform.release(), arch=platform.machine(),
                         python=sys.version, clock=vars(time.get_clock_info("monotonic")), cpu_count=os.cpu_count(),
                         start_utc_ns=time.time_ns(), pressure=pressure(), cache="UNKNOWN",
                         registration_sha256=digest(PLAN.read_bytes()), request_ascii=probe.PAYLOAD.decode("ascii")))
    suite = LinuxWorkerTests()
    for number, mode in enumerate(ORDER, 1):
        row = dict(number=number, mode=mode, disposition="HOLD", before=pressure(), start_utc_ns=time.time_ns())
        row["origin_ns"] = now()
        try:
            require(now() - start < 120_000_000_000, "campaign budget")
            pair(row, worker, probe, suite)
            row["disposition"] = "PASS"
        except Exception as exc:
            row["exception_type"] = type(exc).__name__
            raise
        finally:
            row.update(end_ns=now(), end_utc_ns=time.time_ns(), after=pressure())
            emit(f"pair-{number:02d}", row)
    verify_sources()
    require(not git("status", "--porcelain"), "worktree change")
    emit("end", dict(status="PASS", sources_unchanged=True, wall_ns=now() - start,
                     count=len(ORDER), end_utc_ns=time.time_ns(), pressure=pressure(), cause="UNKNOWN"))


if __name__ == "__main__":
    main()
