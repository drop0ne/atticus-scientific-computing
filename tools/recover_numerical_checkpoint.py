"""Restore one set of original R35 through R38 CI captures from the public machine checkpoint."""
import argparse
import base64
import gzip
import hashlib
import io
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.numerical_cycle import FILES, MAX_CAPTURE_BYTES, R35_FILES, R36_FILES, R37_FILES, read


def recover(archive, event, revision, output):
    """Check the revision, exact inventory, sizes and digests before creating a fresh directory."""
    record = read(archive)
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or event not in ("pull_request", "push"):
        raise ValueError("invalid producer or event")
    capture = record["scientific_evidence"][event]
    origin = record["main_commit" if event == "push" else "pr_head"]
    inventories = {"ASC-CP-20261208-R35": R35_FILES, "ASC-CP-20261208-R36": R36_FILES, "ASC-CP-20261208-R37": R37_FILES,
                   "ASC-CP-20261208-R38": FILES}
    if record.get("checkpoint") not in inventories:
        raise ValueError("unknown numerical checkpoint")
    names = (*inventories[record["checkpoint"]], "manifest.json")
    if (origin != revision
            or capture["source_revision"] != revision or set(capture["files"]) != set(names)):
        raise ValueError("checkpoint, producer or capture inventory mismatch")
    checked = {}
    for name in names:
        item = capture["files"][name]
        size = item["bytes"]
        if type(size) is not int or not 0 < size <= MAX_CAPTURE_BYTES or item["encoding"] != "gzip+base64":
            raise ValueError("invalid capture bounds")
        packed = base64.b64decode(item["payload"], validate=True)
        if len(packed) != item["compressed_bytes"] or hashlib.sha256(packed).hexdigest() != item["compressed_sha256"]:
            raise ValueError("compressed capture mismatch")
        with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:
            data = stream.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("original capture mismatch")
        checked[name] = data
    output.mkdir(exist_ok=False)
    for name, data in checked.items():
        with (output/name).open("xb") as target:
            target.write(data)
    return len(checked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--event", choices=("pull_request", "push"), required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        count = recover(args.archive, args.event, args.revision, args.output)
        print(f"Recovered {count} original captures for {args.revision}")
    except (OSError, ValueError, TypeError, KeyError, EOFError) as exc:
        parser.exit(1, str(exc) + "\n")
