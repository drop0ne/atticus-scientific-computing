"""Download, inspect, install, and test only the reviewed symbolic trial wheels."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import venv
from email import policy
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

from check_runtime import observed_runtime, verify_runtime
from validate_state import ROOT, load

def require(condition, message):
    if not condition:
        raise ValueError(message)

def blob_hash(data):
    """Git SHA-1 blob identity, not a cryptographic security guarantee."""
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data, usedforsecurity=False).hexdigest()

def verify_wheel(path, record):
    """Compare artifact digest, packaging metadata and original license before import."""
    require(path.name == record["wheel"], "Unexpected wheel name")
    require(hashlib.sha256(path.read_bytes()).hexdigest() == record["sha256"], "Wheel digest mismatch")
    with ZipFile(path) as z:
        names = z.namelist()
        metadata_paths = [n for n in names if n.endswith(".dist-info/METADATA")]
        require(len(metadata_paths) == 1, "Expected one wheel METADATA")
        prefix = metadata_paths[0].rsplit("/", 1)[0] + "/"
        meta = BytesParser(policy=policy.default).parsebytes(z.read(metadata_paths[0]))
        tags = BytesParser(policy=policy.default).parsebytes(z.read(prefix + "WHEEL"))
        require(meta["Name"].lower() == record["name"] and meta["Version"] == record["version"], "Package identity mismatch")
        require("py3-none-any" in tags.get_all("Tag", []) and tags.get("Root-Is-Purelib", "").lower() == "true", "Non-universal or native wheel")
        required = []
        for dep in meta.get_all("Requires-Dist", []):
            specification, separator, marker = dep.partition(";")
            if separator and re.fullmatch(r"\s*extra\s*==\s*['\"][A-Za-z0-9_.-]+['\"]\s*", marker):
                continue
            require(not separator, "Unexpected conditional mandatory requirement")
            match = re.match(r"\s*([A-Za-z0-9_.-]+)", specification)
            require(match is not None, "Malformed dependency")
            required.append(match.group(1).lower())
        require(sorted(required) == sorted(record["declared_required"]), "Unexpected mandatory dependency graph")
        license_paths = [n for n in names if n.startswith(prefix) and n.rsplit("/", 1)[-1].upper() in {"LICENSE", "LICENSE.TXT", "LICENSE.RST"}]
        require(bool(license_paths), "Wheel license missing")
        matched = [n for n in license_paths if blob_hash(z.read(n)) == record["license_blob"] or blob_hash(z.read(n).replace(b"\r\n", b"\n")) == record["license_blob"]]
        require(bool(matched), "Wheel license differs from reviewed release source")
    return {"name": record["name"], "version": record["version"], "sha256": record["sha256"], "license_match": True, "required": required}

def run(python, *args, timeout=180):
    subprocess.run([str(python), *args], cwd=ROOT, check=True, timeout=timeout)

def main():
    target = load("runtime.json")
    verify_runtime(observed_runtime(), target)
    trial = load("symbolic_trial.json")
    require(trial["status"] == "TRIAL_ONLY_NOT_APPROVED" and trial["production_enabled"] is False, "Unexpected trial scope")
    with tempfile.TemporaryDirectory(prefix="asc-symbolic-") as temp:
        root = Path(temp)
        env = root / "venv"
        wheels = root / "wheels"
        wheels.mkdir()
        venv.EnvBuilder(with_pip=True).create(env)
        python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        lock = ROOT / trial["lock_path"]
        run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "download", "--index-url", "https://pypi.org/simple", "--no-deps", "--only-binary=:all:", "--require-hashes", "-r", str(lock), "--dest", str(wheels))
        require({p.name for p in wheels.iterdir()} == {p["wheel"] for p in trial["packages"]}, "Unexpected wheel set")
        results = [verify_wheel(wheels / p["wheel"], p) for p in trial["packages"]]
        print(json.dumps({"trial": trial["id"], "wheel_verification": results}, sort_keys=True), flush=True)
        run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "install", "--no-index", "--find-links", str(wheels), "--no-deps", "--only-binary=:all:", "--require-hashes", "-r", str(lock))
        run(python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "check")
        run(python, "-I", str(ROOT / "trials/symbolic_benchmarks.py"), timeout=120)
        print(json.dumps({"trial": trial["id"], "status": "PASS", "runtime": observed_runtime(), "scope": "fixed synthetic fixtures only", "production_enabled": False}, sort_keys=True), flush=True)

if __name__ == "__main__":
    main()
