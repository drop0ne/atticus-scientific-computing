"""Replay one archived Windows default-profile arithmetic row using its source checkout.

Usage: python tools/verify_windows_default_receipt.py record.json [--request original.bin]
       [--checkout /path/to/producer-checkout]
For a bare worker receipt, supply both --revision (full producer SHA) and --request.
The verifier reads local files only and never launches a worker.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
RUNNER = "tools/run_windows_default_profile.py"
MAX_RECORD_BYTES = 512 * 1024


def _read(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("empty file or size exceeds the receipt/request limit")
    return data


def _fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate receipt field")
        result[key] = value
    return result


def _reject_number(value):
    raise ValueError("nonstandard JSON number")


def _clean_source(checkout, revision):
    """Compare tracked source and staged resources to HEAD using read-only Git commands."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=checkout, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10).stdout.strip()
    if git("rev-parse", "--show-prefix") or git("rev-parse", "--verify", "HEAD") != revision.encode("ascii"):
        raise ValueError("source checkout revision differs from the producer revision")
    paths = ("asc", RUNNER, "state/resource_policy.json", ".python-version")
    if (git("diff", "--name-only", "--no-ext-diff", "--no-textconv", "HEAD", "--", *paths)
            or git("ls-files", "--others", "--exclude-standard", "--", "asc")):
        raise ValueError("source checkout has local changes to verifier or worker inputs")


def _producer_hash(checkout, saved):
    # Git can materialize the producer's tracked Python text as LF or CRLF.
    source = (checkout / RUNNER).read_bytes().replace(b"\r\n", b"\n")
    return saved in (hashlib.sha256(source).hexdigest(), hashlib.sha256(source.replace(b"\n", b"\r\n")).hexdigest())


def replay(record, request_path, revision, checkout):
    if type(record) is not dict:
        raise ValueError("expected one arithmetic JSON object")
    wrapped = "receipt" in record
    row = record["receipt"] if wrapped else record
    if type(row) is not dict or row.get("mode") != "arithmetic" or row.get("admission") != "HOLD":
        raise ValueError("expected a single arithmetic worker receipt with admission HOLD")
    if wrapped:
        if (record.get("scope") != "WINDOWS_DEFAULT_DENY_PROFILE_MEASUREMENT" or record.get("kind") != "ARITHMETIC"
                or record.get("section") != "arithmetic" or type(record.get("schema_version")) is not int
                or record["schema_version"] != 1 or type(record.get("padded")) is not bool
                or row.get("case") != record.get("case")):
            raise ValueError("arithmetic record metadata differs from its worker receipt")
        if revision is not None and revision != record.get("revision"):
            raise ValueError("supplied revision differs from the arithmetic record")
        revision = record.get("revision")
    elif request_path is None or revision is None:
        raise ValueError("bare worker receipt requires the original request and producer revision")
    if type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("producer revision must be a full lowercase Git SHA")
    _clean_source(checkout, revision)
    if wrapped and not _producer_hash(checkout, record.get("runner_sha256")):
        raise ValueError("producer runner SHA-256 differs from the source checkout")

    sys.path.insert(0, str(checkout))
    from asc import dev_windows_default_check
    from asc.contracts import MAX_REQUEST_BYTES
    from asc.dev_windows_transport import CASES, transport_request
    if Path(dev_windows_default_check.__file__).resolve().parents[1] != checkout:
        raise ValueError("offline verifier module is outside the selected source checkout")
    if row.get("case") not in CASES or row.get("scope") != "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL":
        raise ValueError("unsupported receipt scope or arithmetic fixture")
    canonical = transport_request(row["case"])
    if wrapped:
        if record["padded"] and row["case"] != "add":
            raise ValueError("the producer pads only its addition fixture")
        wire = canonical.ljust(MAX_REQUEST_BYTES, b" ") if record["padded"] else canonical
        if request_path is not None and _read(request_path, MAX_REQUEST_BYTES) != wire:
            raise ValueError("original request bytes differ from this exact fixture and padding")
    else:
        wire = _read(request_path, MAX_REQUEST_BYTES)
    sha = hashlib.sha256(wire).hexdigest()
    if row.get("request_sha256") != sha:
        raise ValueError("request SHA-256 differs from the archived worker receipt")
    assessment = dev_windows_default_check.assess_worker(row, wire)
    errors = list(assessment["errors"])
    if wrapped and json.dumps(record.get("assessment"), sort_keys=True) != json.dumps(assessment, sort_keys=True):
        errors.append("saved assessment disagrees with independent replay")
    if assessment["status"] != "RECORDED" and not errors:
        errors.append("native evidence is incomplete")
    return {"status": "INVALID" if errors else "VERIFIED", "errors": errors, "assessment": assessment,
            "revision": revision, "case": row["case"], "request_bytes": len(wire), "request_sha256": sha}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("receipt", type=Path, help="one ARITHMETIC record or one bare worker receipt")
    parser.add_argument("--request", type=Path, help="original unframed input bytes, preserving trailing padding")
    parser.add_argument("--revision", help="full producer commit, required for a bare worker receipt")
    parser.add_argument("--checkout", type=Path, default=ROOT, help="trusted local checkout at the producer revision")
    args = parser.parse_args(argv)
    try:
        record = json.loads(_read(args.receipt, MAX_RECORD_BYTES).decode("utf-8"),
                            object_pairs_hook=_fields, parse_constant=_reject_number)
        result = replay(record, args.request, args.revision, args.checkout.resolve(strict=True))
    except (OSError, ImportError, subprocess.SubprocessError):
        result = {"status": "INVALID", "errors": ["cannot read receipt, original request, or verified source checkout"]}
    except (ValueError, RecursionError, TypeError) as exc:
        result = {"status": "INVALID", "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=True, separators=(",", ":"), sort_keys=True))
    return int(result["status"] != "VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
