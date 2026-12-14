"""Append-only trusted developer checkpoint store, one directory per request.

Use a private, single-writer local filesystem supporting hard links. Supply the
reviewed schedule from outside this directory, including the independently
retained high-water digest on restore. This module supplies no remote trust.
"""
import json
import os
from pathlib import Path
import tempfile

from asc.conditional_provenance import verify
from asc.conditional_wire import canonical, decode
from asc.contracts import require


def _slot(directory, depth):
    return Path(directory) / f"step-{depth}.json"


def _bundle(raw, descriptor, anchor):
    return canonical({"sidecar": decode(raw), "descriptor": descriptor, "receipt": anchor})


def _read(path):
    with path.open("rb") as stream:
        data = stream.read(32769)
    require(0 < len(data) <= 32768, "BUNDLE_SIZE")
    try:
        record = json.loads(data)
        require(type(record) is dict and set(record) == {"sidecar", "descriptor", "receipt"}
                and canonical(record) == data, "BUNDLE_FORMAT")
    except (UnicodeError, RecursionError) as exc:
        raise ValueError("BUNDLE_FORMAT") from exc
    return record


def _same_prefix(old, new):
    left, right = decode(old), decode(new)
    require(len(right["steps"]) == 2 and canonical(dict(right, steps=right["steps"][:1])) == old
            and len(left["steps"]) == 1, "CONFLICT")


def restore(directory, anchors, source, high_water):
    """Return the verified head only. No fallback on corrupt or missing data."""
    require(type(anchors) is list and 1 <= len(anchors) <= 2, "UNTRUSTED")
    require(_slot(directory, 1).is_file(), "MISSING_PREFIX")
    depth = 2 if _slot(directory, 2).exists() else 1
    require(depth <= len(anchors) and high_water == anchors[depth - 1]["sidecar_sha256"],
            "ROLLBACK")
    previous = None
    for i in range(depth):
        record = _read(_slot(directory, i + 1))
        require(record["receipt"] == anchors[i], "RECEIPT_SUBSTITUTION")
        raw = canonical(record["sidecar"])
        child = verify(raw, anchors[i], source, record["descriptor"])
        if previous is not None:
            _same_prefix(previous, raw)
        previous = raw
    return previous, child


def publish(directory, raw, descriptor, anchors, source, high_water):
    """Verify first, then install a complete bundle atomically without replacement.

    high_water is None only for a new chain. It is the previously retained head
    on append/retry. Never recover it from a submitted bundle.
    """
    directory = Path(directory)
    depth = len(decode(raw)["steps"])
    require(type(anchors) is list and depth <= len(anchors) <= 2, "UNTRUSTED")
    anchor = anchors[depth - 1]
    path = _slot(directory, depth)
    latest = 2 if _slot(directory, 2).exists() else int(_slot(directory, 1).exists())
    require(latest <= depth, "ROLLBACK")
    require(depth <= latest + 1, "MISSING_PREFIX")
    if latest:
        current, _ = restore(directory, anchors, source, high_water)
        if latest == depth:
            require(current == raw, "CONFLICT")
        else:
            _same_prefix(current, raw)
    else:
        require(high_water is None, "ROLLBACK")
    verify(raw, anchor, source, descriptor)
    data = _bundle(raw, descriptor, anchor)
    require(len(data) <= 32768, "BUNDLE_SIZE")
    if latest == depth:
        require(canonical(_read(path)) == data, "CONFLICT")
        return "IDENTICAL_RETRY"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
        stage = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stage.unlink(missing_ok=True)
            raise
    try:
        os.link(stage, path)
        if os.name == "posix":
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    except FileExistsError as exc:
        raise ValueError("CONFLICT") from exc
    finally:
        stage.unlink(missing_ok=True)
    return "COMMITTED"
