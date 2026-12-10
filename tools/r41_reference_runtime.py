"""Build and validate a relocatable Linux runtime for the registered historical replay."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "state/r41_reference_inputs.json"
LIBDIR = Path("sysroot/usr/lib/x86_64-linux-gnu")
PYTHON = Path("python/bin/python3.14")
LOADER = LIBDIR / "ld-linux-x86-64.so.2"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_package(entry, cache):
    dest = cache / entry["filename"]
    def validate(path):
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == entry["bytes"]
                and digest(path) == entry["sha256"], "Source package fingerprint mismatch: " + dest.name)
    if dest.exists():
        validate(dest)
        return dest
    failures = []
    for url in entry["urls"]:
        try:
            request = urllib.request.Request(url, headers={"Accept": "application/octet-stream",
                                                         "User-Agent": "ASC-reference-qualification"})
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as f:
                tmp = Path(f.name)
                try:
                    with urllib.request.urlopen(request, timeout=45) as upstream:
                        require(upstream.geturl().startswith("https://"), "Unexpected download protocol")
                        remaining = entry["bytes"]
                        while remaining:
                            data = upstream.read(min(1024 * 1024, remaining))
                            require(data, "Premature end of source package")
                            remaining -= len(data)
                            f.write(data)
                        require(not upstream.read(1), "Oversize source package")
                    f.flush()
                    validate(tmp)
                    os.replace(tmp, dest)
                finally:
                    tmp.unlink(missing_ok=True)
            return dest
        except (OSError, urllib.error.URLError) as exc:
            failures.append(str(exc))
    raise OSError(f"Unable to acquire {dest.name}: {failures}")


def install_python(archive, directory):
    """Materialize only registered interpreter files; exclude tests, bytecode and third-party code."""
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            name = PurePosixPath(member.name)
            in_stdlib = name.parts[:2] == ("lib", "python3.14")
            if in_stdlib:
                if ({"site-packages", "__pycache__"} & set(name.parts) or name.parts[2:3] == ("test",)
                        or name.suffix in (".pyc", ".pyo")):
                    continue
            elif str(name) not in ("lib/libpython3.14.so.1.0", "bin/python3.14"):
                continue
            if member.isdir():
                continue
            require(not name.is_absolute() and ".." not in name.parts and member.isreg(),
                    "Unexpected selected CPython archive member")
            dest = directory / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, dest.open("xb") as target:
                shutil.copyfileobj(src, target)
            dest.chmod(0o755 if str(name) == "bin/python3.14" else 0o644)


def install_deb(package, members, destination):
    """Copy selected ELF files by exact package member and install their registered SONAMEs."""
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        subprocess.run(["dpkg-deb", "--extract", str(package), staging], check=True)
        for member, name in members.items():
            src = Path(staging) / "usr/lib/x86_64-linux-gnu" / member
            dest = destination / name
            require(src.is_file() and not src.is_symlink(), "Missing regular system library: " + member)
            with src.open("rb") as input_stream, dest.open("xb") as output:
                require(input_stream.read(4) == b"\x7fELF", "Expected ELF: " + member)
                input_stream.seek(0)
                shutil.copyfileobj(input_stream, output)
            dest.chmod(0o755 if name.startswith("ld-linux") else 0o644)


def content_identity(instance):
    """Fingerprint every allowed file and reject aliases and unexpected entries."""
    entries = []
    for prefix in ("python", "sysroot"):
        base = instance / prefix
        require(base.is_dir() and not base.is_symlink(), "Missing runtime root: " + prefix)
        for path in sorted(base.rglob("*")):
            require(not path.is_symlink(), "Runtime link is not registered: " + str(path))
            if path.is_dir():
                continue
            require(path.is_file(), "Unexpected runtime object: " + str(path))
            entries.append([path.relative_to(instance).as_posix(), path.stat().st_size, digest(path)])
    encoded = json.dumps(entries, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return {"files": len(entries), "sha256": hashlib.sha256(encoded).hexdigest()}


def prepare(instance, cache):
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "Expected Linux x86-64")
    spec = json.loads(LOCK.read_bytes())
    instance.mkdir(parents=True, exist_ok=False)
    cache.mkdir(parents=True, exist_ok=True)
    python = source_package(spec["python"], cache)
    install_python(python, instance / "python")
    lib = instance / LIBDIR
    lib.mkdir(parents=True)
    packages = {}
    for name, row in spec["packages"].items():
        archive = source_package(row, cache)
        install_deb(archive, row["members"], lib)
        packages[name] = {k: row[k] for k in ("version", "sha256", "bytes")}
    identity = content_identity(instance)
    require(identity == spec["runtime_tree"], "Extracted reference runtime fingerprint mismatch")
    record = {"schema": "ASC-B04-REFERENCE-CONSTRUCTION-1", "status": "PASS",
              "identity_class": spec["source_class"], "instance": str(instance), "instance_id": uuid.uuid4().hex,
              "runtime_tree": identity, "lock_sha256": digest(LOCK), "python_archive_sha256": spec["python"]["sha256"],
              "packages": packages, "system": platform.system(), "machine": platform.machine()}
    (instance / "construction.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def reference_worker_command(instance, argv):
    """Return the isolated pinned Python invocation after verifying the installed closure."""
    instance = Path(instance).resolve()
    lock = json.loads(LOCK.read_bytes())
    record = json.loads((instance / "construction.json").read_bytes())
    require(record["status"] == "PASS" and record["lock_sha256"] == digest(LOCK)
            and record["runtime_tree"] == lock["runtime_tree"] == content_identity(instance),
            "Unqualified reference runtime fingerprint")
    require(list(argv)[:3] == ["-I", "-B", "-S"], "Reference workers require isolated, source-only execution")
    paths = [str(instance / "python/lib"), str(instance / LIBDIR)]
    require(all(":" not in p for p in paths), "Invalid reference library path")
    return ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LC_ALL=C", "TZ=UTC",
            str(instance / LOADER), "--inhibit-cache", "--glibc-hwcaps-mask", "",
            "--library-path", ":".join(paths), str(instance / PYTHON), *map(str, argv)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--instance", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.instance.resolve(), args.cache.resolve()), sort_keys=True))


if __name__ == "__main__":
    main()
