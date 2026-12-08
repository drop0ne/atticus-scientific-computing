"""Build the fixed, offline-installable exact SDK wheel from one immutable Git tree."""
import argparse
import base64
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "atticus_scientific_devkit"
TAG = "cp314-none-linux_x86_64"
PRIVATE = "_asc_exact_runtime"
MODULES = (
    "__init__", "contracts", "dev_arithmetic", "dev_definite_integral", "dev_matrix",
    "dev_matrix_check", "dev_polynomial", "dev_scalar_chain", "dev_windows_python_child",
    "dev_worker", "dev_worker_child", "evidence", "local", "local_kernel", "registry",
    "resources", "reviewed_requests",
)
GUIDES = ("LOCAL_INTERFACE", "DEVELOPER_ARITHMETIC", "POLYNOMIALS", "MATRICES", "WINDOWS_DEFAULT_DENY_PROFILE")
FILES = (
    *(f"asc/{name}.py" for name in MODULES),
    ".python-version", "state/resource_policy.json", "state/local_capabilities.json",
    *(f"docs/{name}.md" for name in GUIDES),
    "LICENSE", "NOTICE",
)


def source_revision(revision):
    """Resolve the exact commit or prove a historical producer's original tree from its commit bytes."""
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("a full commit SHA is required")
    found = subprocess.run(["git", "cat-file", "-t", revision], cwd=ROOT, capture_output=True)
    if found.returncode == 0:
        if found.stdout.strip() != b"commit":
            raise ValueError("source must identify a commit")
        return revision
    record = json.loads((ROOT / "evidence/linux_exact_devkit_001/producer.json").read_bytes())
    raw = record["raw_commit_utf8"].encode("utf-8")
    digest = hashlib.sha1(b"commit " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
    public = record["published_revision"]
    if (digest != revision or record["local_revision"] != revision or
            not re.fullmatch("[0-9a-f]{40}", public)):
        raise ValueError("no verified equivalent source for missing producer")
    tree = subprocess.check_output(["git", "rev-parse", public + "^{tree}"], cwd=ROOT).strip()
    if raw.splitlines()[0] != b"tree " + tree:
        raise ValueError("published tree and original commit disagree")
    return public


def from_commit(revision):
    """Read the whitelisted files from an immutable commit independently of worktree edits."""
    revision = source_revision(revision)
    # cat-file preserves raw bytes even when the caller's checkout uses autocrlf.
    requests = "".join(f"{revision}:{name}\n" for name in FILES).encode("ascii")
    response = io.BytesIO(subprocess.check_output(["git", "cat-file", "--batch"], input=requests, cwd=ROOT))
    sources = {}
    for name in FILES:
        header = response.readline().split()
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"missing package source {name}")
        size = int(header[2])
        if not 0 < size <= 512 * 1024:
            raise ValueError("package source outside size bounds")
        sources[name] = response.read(size)
        if len(sources[name]) != size or response.read(1) != b"\n":
            raise ValueError("incomplete source blob")
    if response.read(1):
        raise ValueError("unexpected source response")
    return sources


def build(revision, directory):
    """Write a normalized wheel to a new filename; return its path, byte count and SHA-256."""
    sources = from_commit(revision)
    version = "0.0.0.dev0+g" + revision[:12]
    info = f"{NAME}-{version}.dist-info"
    names = {}
    for name, data in sources.items():
        destination = f"{info}/licenses/{name}" if name in ("LICENSE", "NOTICE") else f"{PRIVATE}/{name}"
        names[destination] = data
    inventory = {"schema": "ASC-EXACT-DEVKIT-1", "source_commit": revision,
                 "source_sha256": {p: hashlib.sha256(data).hexdigest() for p, data in sources.items()},
                 "scope": "UNRELEASED_TRUSTED_LINUX_EXACT_SDK", "python": "CPython 3.14.10 standard-GIL",
                 "external_runtime": ["Linux x86_64", "procfs", "/usr/bin/prlimit"], "vendored_dependencies": []}
    names[f"{info}/asc-inventory.json"] = json.dumps(inventory, sort_keys=True, indent=2).encode() + b"\n"
    names[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.4\nName: atticus-scientific-devkit\nVersion: {version}\n"
        "Summary: Unreleased ASC exact Linux developer package\nRequires-Python: ==3.14.10\n"
        "License-Expression: Apache-2.0\nLicense-File: LICENSE\nLicense-File: NOTICE\n\n"
    ).encode()
    names[f"{info}/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: ASC fixed exact SDK builder\nRoot-Is-Purelib: false\nTag: {TAG}\n"
    ).encode()
    # Non-executable, relative .pth entry isolates worker state and its Python pin from other packages.
    names[f"{NAME}.pth"] = (PRIVATE + "\n").encode("ascii")
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in sorted(names.items()):
        raw_digest = hashlib.sha256(data).digest()
        encoded = base64.urlsafe_b64encode(raw_digest).decode("ascii").rstrip("=")
        writer.writerow([name, "sha256=" + encoded, len(data)])
    writer.writerow([f"{info}/RECORD", "", ""])
    names[f"{info}/RECORD"] = record.getvalue().encode("utf-8")
    path = directory / f"{NAME}-{version}-{TAG}.whl"
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as wheel:
        for name, data in sorted(names.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            wheel.writestr(entry, data)
    raw = output.getvalue()
    with path.open("xb") as stream:
        stream.write(raw)
    return path, {"filename": path.name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.revision, args.directory)[1], sort_keys=True))
