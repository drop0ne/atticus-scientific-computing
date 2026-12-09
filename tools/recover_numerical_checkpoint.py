"""Restore one set of original R35 through R38 CI captures from the public machine checkpoint."""
import argparse
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import unique_object
from tools.numerical_cycle import MAX_CAPTURE_BYTES, R35_FILES, R36_FILES, R37_FILES, R38_FILES, read


def recover(archive, event, revision, output, component="science"):
    """Check the revision, exact inventory, sizes and digests before creating a fresh directory."""
    record = read(archive)
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or event not in ("pull_request", "push"):
        raise ValueError("invalid producer or event")
    origin = record["main_commit" if event == "push" else "pr_head"]
    inventories = {"ASC-CP-20261208-R35": R35_FILES, "ASC-CP-20261208-R36": R36_FILES, "ASC-CP-20261208-R37": R37_FILES,
                   "ASC-CP-20261208-R38": R38_FILES}
    if record.get("checkpoint") not in inventories:
        raise ValueError("unknown numerical checkpoint")
    if component == "science":
        capture = record["scientific_evidence"][event]
        names = (*inventories[record["checkpoint"]], "manifest.json")
    elif component == "devkit" and record["checkpoint"] in ("ASC-CP-20261208-R37", "ASC-CP-20261208-R38"):
        capture = record["devkit_evidence"][event]
        names = ("qualification.json",)
    else:
        raise ValueError("component unavailable for this checkpoint")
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
        if component == "devkit":
            receipt = json.loads(data, object_pairs_hook=unique_object)
            if (not isinstance(receipt, dict) or receipt.get("schema") != "ASC-DEVKIT-QUALIFICATION-1"
                    or receipt.get("revision") != revision):
                raise ValueError("installed-package receipt identity mismatch")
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
    parser.add_argument("--component", choices=("science", "devkit"), default="science")
    args = parser.parse_args()
    try:
        count = recover(args.archive, args.event, args.revision, args.output, args.component)
        print(f"Recovered {count} original captures for {args.revision}")
    except (OSError, ValueError, TypeError, KeyError, EOFError) as exc:
        parser.exit(1, str(exc) + "\n")
