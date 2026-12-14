"""Two remaining developer-only jobs. Import the pinned original pair without changes."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs/r43-a02-measurement.json"
REQUEST = "5025ed2391871924d2c666d7b8837786ee844751e45b545df4c9b4a254625582"
now = time.monotonic_ns


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def main():
    start = now()
    env = os.environ
    first = env["ASC_FIRST"]
    schedule = {"OFF": ("OFF", "ON", "ON", "OFF"), "ON": ("ON", "OFF", "OFF", "ON")}
    order = schedule[first] * 3
    require(env.get("GITHUB_REPOSITORY") == "drop0ne/atticus-scientific-computing"
            and env.get("GITHUB_EVENT_NAME") == "push" and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and env.get("GITHUB_REF") == "refs/heads/asc/research-r43-ready-a02"
            and env.get("ASC_HOST") == "github-hosted" and env.get("GITHUB_JOB") == "first_" + first.lower(), "host scope")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    revision = git("rev-parse", "HEAD")
    parent = git("show", "-s", "--format=%P", "HEAD")
    plan = json.loads(PLAN.read_bytes())
    require(revision == event["after"] == env["ASC_HEAD"] == env["GITHUB_SHA"]
            and parent == plan["merge"] and (event["before"] == parent or
            (event["created"] is True and event["before"] == "0" * 40)) and not git("status", "--porcelain"), "checkout")
    require(tuple(plan["order"][first]) == order and plan["request_sha256"] == REQUEST, "registration")
    require(sorted(git("diff", "--name-only", parent, revision).splitlines()) == plan["additions"], "isolated changes")

    def verify_sources():
        for path, pin in plan["sources_sha256"].items():
            require(digest((ROOT / path).read_bytes()) == pin, "source change")

    verify_sources()
    sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
    from tools.r43_readiness import emit, pressure, pair
    from tools import measure_exact_readiness as probe
    from tests.test_dev_worker import LinuxWorkerTests, encode, request, LINUX_X64, PINNED
    from asc import dev_worker as worker

    require(LINUX_X64 and PINNED and sys.version_info[:3] == (3, 14, 10) and sys.flags.isolated
            and sys.dont_write_bytecode and worker.LAUNCHER == "/usr/bin/prlimit", "runtime")
    require(encode(request()) == probe.PAYLOAD and digest(probe.PAYLOAD) == REQUEST, "fixture")
    emit("context", dict(revision=revision, tree=git("rev-parse", "HEAD^{tree}"), run_id=env["GITHUB_RUN_ID"],
                         attempt=env["GITHUB_RUN_ATTEMPT"], event=env["GITHUB_EVENT_NAME"], first=first, parent=parent,
                         job=env["GITHUB_JOB"], image=env.get("ImageOS"), build=env.get("ImageVersion"),
                         os=platform.freedesktop_os_release(), kernel=platform.release(), arch=platform.machine(),
                         python=sys.version, clock=vars(time.get_clock_info("monotonic")), cpu_count=os.cpu_count(),
                         start_utc_ns=time.time_ns(), pressure=pressure(), cache="UNKNOWN",
                         registration_sha256=digest(PLAN.read_bytes()), request_ascii=probe.PAYLOAD.decode("ascii")))
    suite = LinuxWorkerTests()
    for number, mode in enumerate(order, 1):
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
                     count=len(order), end_utc_ns=time.time_ns(), pressure=pressure(), cause="UNKNOWN"))


if __name__ == "__main__":
    main()
