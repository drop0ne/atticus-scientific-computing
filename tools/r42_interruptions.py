"""Process-exit controls for a single-writer POSIX append, on private copies.

The named checkpoint slots and the detached high-water evidence determine
recovery. Staging files are inspected for these tests only. A process exit
does not simulate power loss, kernel failure or concurrent publication.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import time
import traceback

from asc.conditional_wire import canonical
from asc.contracts import require
from tools.r42_checkpoint import publish, restore


BEFORE_LINK = ("BEFORE_STAGE", "STAGE_CREATED", "PARTIAL_WRITE", "WRITE_RETURNED",
               "FLUSHED", "FILE_SYNCED", "STAGE_CLOSED")
AFTER_LINK = ("LINKED", "DIRECTORY_SYNCED", "STAGE_UNLINKED")
STAGES = BEFORE_LINK + AFTER_LINK


def _interrupt(target, directory, expected, append):
    """Install hooks in the forked child only. Exercise the real publication path."""
    def stop(stage):
        if target == stage:
            os._exit(80 + STAGES.index(stage))

    create = tempfile.NamedTemporaryFile
    sync, link, unlink = os.fsync, os.link, os.unlink
    stage_path = None

    def open_stage(*args, **kwargs):
        nonlocal stage_path
        stop("BEFORE_STAGE")
        file = create(*args, **kwargs)
        stage_path = Path(file.name)
        require(stage_path.parent == directory, "STAGE_DIRECTORY")
        stop("STAGE_CREATED")
        write, flush = file.write, file.flush

        def write_stage(data):
            require(data == expected, "STAGE_CONTENT")
            if target == "PARTIAL_WRITE":
                half = len(data) // 2
                require(write(data[:half]) == half, "SHORT_WRITE")
                flush()
                stop("PARTIAL_WRITE")
            count = write(data)
            stop("WRITE_RETURNED")
            return count

        def flush_stage():
            flush()
            stop("FLUSHED")

        file.write, file.flush = write_stage, flush_stage
        return file

    def sync_stage(fd):
        sync(fd)
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            stop("DIRECTORY_SYNCED")
        else:
            stop("FILE_SYNCED")

    def install(src, dst):
        require(src == stage_path and dst == directory / "step-2.json", "LINK_PATH")
        stop("STAGE_CLOSED")
        link(src, dst)
        stop("LINKED")

    def cleanup(path):
        unlink(path)
        if path == stage_path:
            stop("STAGE_UNLINKED")

    tempfile.NamedTemporaryFile = open_stage
    os.fsync, os.link, os.unlink = sync_stage, install, cleanup
    append()
    raise AssertionError("Unreached interruption " + target)


def _residue(directory, target, expected):
    extra = [p for p in directory.iterdir() if p.name not in ("step-1.json", "step-2.json")]
    if target in ("BEFORE_STAGE", "STAGE_UNLINKED"):
        require(not extra, "UNEXPECTED_STAGING_FILE")
        return None
    require(len(extra) == 1, "STAGING_COUNT")
    data = extra[0].read_bytes()
    if target == "WRITE_RETURNED":
        # The buffered writer may already have issued a kernel write.
        require(expected.startswith(data), "BUFFERED_WRITE")
    else:
        length = {"STAGE_CREATED": 0, "PARTIAL_WRITE": len(expected) // 2}.get(target, len(expected))
        require(data == expected[:length], "STAGING_BYTES")
    if target in AFTER_LINK:
        require(extra[0].samefile(directory / "step-2.json"), "ATOMIC_LINK")
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _trial(target, directory, prefix, terminal, anchors, source, expected):
    first, second = directory / "step-1.json", directory / "step-2.json"
    with first.open("xb") as stream:
        stream.write(prefix)
    h1, h2 = (row["sidecar_sha256"] for row in anchors)
    raw, descriptor = terminal

    def attempt(water):
        return publish(directory, raw, descriptor, anchors, source, water)

    initial = restore(directory, anchors, source, h1)
    start = time.perf_counter_ns()
    pid = os.fork()
    if pid == 0:
        try:
            _interrupt(target, directory, expected, lambda: attempt(h1))
        except BaseException:
            traceback.print_exc()
        finally:
            os._exit(2)
    _, status, usage = os.wait4(pid, 0)
    elapsed = time.perf_counter_ns() - start
    code = os.waitstatus_to_exitcode(status)
    require(code == 80 + STAGES.index(target), f"INTERRUPTION {target} exit {code}")
    committed = target in AFTER_LINK
    require(first.read_bytes() == prefix and second.exists() == committed, "SLOT_STATE")
    residue = _residue(directory, target, expected)
    # Choose the previously registered digest from the expected boundary,
    # never from the submitted record or from a leftover stage.
    water, wrong = (h2, h1) if committed else (h1, h2)
    try:
        restore(directory, anchors, source, wrong)
    except ValueError as error:
        require(str(error) == "ROLLBACK", "WRONG_HIGH_WATER_GUARD")
    else:
        raise ValueError("ACCEPTED_WRONG_HIGH_WATER")
    restored = restore(directory, anchors, source, water)
    require(_canonical_pair(restored) == _canonical_pair(terminal if committed else initial),
            "INTERRUPTED_HEAD")
    if committed:
        require(second.read_bytes() == expected, "INTERRUPTED_BUNDLE")
    retry = attempt(water)
    require(retry == ("IDENTICAL_RETRY" if committed else "COMMITTED"), "RETRY_STATE")
    again = attempt(h2)
    require(again == "IDENTICAL_RETRY" and first.read_bytes() == prefix
            and second.read_bytes() == expected, "NONDETERMINISTIC_RETRY")
    require(_canonical_pair(restore(directory, anchors, source, h2)) == _canonical_pair(terminal),
            "FINAL_RESTORE")
    return {"stage": target, "exit_code": code, "residue": residue, "head_sha256": water,
            "wrong_high_water": "ROLLBACK", "retry": retry, "repeat": again,
            "child_elapsed_ns": elapsed, "child_cpu_s": usage.ru_utime + usage.ru_stime,
            "child_peak_rss_kib": usage.ru_maxrss, "status": "PASS"}


def _canonical_pair(pair):
    return pair[0], canonical(pair[1])


def run(work, anchors, source):
    """Interrupt a verified Gaussian prefix append at the registered boundaries."""
    require(os.name == "posix" and hasattr(os, "fork") and hasattr(os, "wait4"),
            "POSIX_PROCESS_CONTROLS_REQUIRED")
    name = "G-DYADIC/XYZ/YZ"
    stem = name.replace("/", "-")
    slots = Path(work) / "checkpoints" / stem
    prefix = (slots / "step-1.json").read_bytes()
    captures = Path(work) / "captures"
    raw = (captures / (stem + "-2.json")).read_bytes()
    descriptor = json.loads((captures / (stem + "-2.v1.json")).read_bytes())
    chain = anchors["paths"][name]["prefixes"]
    expected = canonical({"sidecar": json.loads(raw), "descriptor": descriptor, "receipt": chain[1]})
    require((slots / "step-2.json").read_bytes() == expected, "INTERRUPTION_CONTROL")
    records = []
    for target in STAGES:
        with tempfile.TemporaryDirectory() as scratch:
            records.append(_trial(target, Path(scratch), prefix, (raw, descriptor),
                                  chain, source, expected))
    require((slots / "step-1.json").read_bytes() == prefix
            and (slots / "step-2.json").read_bytes() == expected, "ORIGINALS_CHANGED")
    return {"status": "PASS", "path": name, "scope": "POSIX_PROCESS_EXIT",
            "prefix_bundle_sha256": hashlib.sha256(prefix).hexdigest(),
            "terminal_bundle_sha256": hashlib.sha256(expected).hexdigest(), "stages": records}
