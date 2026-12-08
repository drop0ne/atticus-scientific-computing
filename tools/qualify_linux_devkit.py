"""Qualify an unreleased exact SDK wheel offline in a fresh, throwaway Linux venv."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import venv

PIN = "3.14.10"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def installed(cases):
    """Exercise installed SDK requests, compare hand-derived exact outputs and retain process receipts."""
    from asc import local
    from asc.contracts import ContractError

    require(Path(local.__file__).is_relative_to(sys.prefix), "SDK import did not resolve inside isolated venv")
    catalog = local.discover()
    advertised = {(c["id"], r) for c in catalog["capabilities"] for r in c["supported_revisions"]}
    require(catalog["host_availability"] == "REQUIRES_PER_RUN_CONTROLS" and not catalog["production_enabled"]
            and not catalog["untrusted_execution"], "wrong profile")
    require(advertised == {(name, rev) for name, rev, _, _ in cases} and len(advertised) == len(cases),
            "examples must cover each advertised revision exactly once")
    rows = []
    for name, rev, arguments, expected in cases:
        payload = local.make_request(name, arguments, capability_revision=rev)
        receipt = local.execute(payload)
        audit = local.verify_result(payload, receipt)
        malformed = json.loads(payload)
        malformed["arguments"]["unexpected"] = True
        try:
            local.execute(json.dumps(malformed).encode("ascii"))
        except ContractError:
            invalid = "REJECTED"
        else:
            invalid = "ACCEPTED"
        passed = (receipt["status"] == "SUCCESS" and receipt["output"] == expected and
                  audit["mathematical"] == "PASS" and audit["byte_binding"] == "MATCH" and invalid == "REJECTED")
        rows.append({"id": name, "revision": rev, "request": payload.decode("ascii"),
                     "receipt": receipt, "expected": expected, "audit": audit, "malformed": invalid, "passed": passed})

    # Exercise the ordinary installed CLI's stdin, domain error, held profile and offline verification.
    def cli(*args, payload=b""):
        p = subprocess.run([sys.executable, "-I", "-B", "-m", "asc.local", *args], input=payload,
                           stdout=subprocess.PIPE, check=False, timeout=15)
        return p.returncode, json.loads(p.stdout)

    first = rows[0]
    request_path = Path("request.json")
    request_path.write_bytes(first["request"].encode("ascii"))
    code, success = cli("run", "-", payload=request_path.read_bytes())
    Path("receipt.json").write_text(json.dumps(success), encoding="ascii")
    verify_code, check = cli("verify", "request.json", "receipt.json")
    invalid_code, invalid_reply = cli("run", "-", payload=b"{}")
    zero = local.make_reviewed_request("division_zero")
    domain_code, domain = cli("run", "--profile", "reviewed-scalar", "-", payload=zero)
    held_code, held = cli("run", "--profile", "windows-default-deny", "-", payload=zero)
    cli_result = {"success": code == 0 and success["output"] == first["expected"],
                  "replay": verify_code == 0 and check["byte_binding"] == "MATCH" and check["mathematical"] == "PASS",
                  "malformed": invalid_code == 2 and invalid_reply["code"] == "INVALID_INPUT",
                  "zero_divisor": domain_code == 1 and domain["code"] == "INVALID_OPERATION" and domain["output"] is None,
                  "held_profile": held_code == 1 and held["code"] == "PROFILE_NOT_ADMITTED" and held["output"] is None}
    return {"passed": all(cli_result.values()) and all(r["passed"] for r in rows),
            "import_inside_venv": True, "catalog": len(catalog["capabilities"]), "cases": rows, "cli": cli_result}


def qualify(revision, directory):
    """Build twice, compare bytes, install without indexes, test, uninstall and verify package absence."""
    from build_linux_devkit import build
    from run_local_math_examples import examples

    require(platform.python_version() == PIN and sys.implementation.name == "cpython"
            and not sysconfig.get_config_var("Py_GIL_DISABLED") and sys.platform == "linux"
            and platform.machine() == "x86_64", "requires pinned Linux x86-64 standard-GIL runtime")
    root = Path(__file__).resolve().parents[1]
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    require(head == revision, "run the qualification from its producer revision")
    directory.mkdir(exist_ok=False)
    env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL") if k in os.environ}
    env.update(PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    with tempfile.TemporaryDirectory(prefix="asc-exact-install-") as tmp:
        clean = Path(tmp)
        one, info = build(revision, directory)
        other, _ = build(revision, clean)
        require(one.read_bytes() == other.read_bytes(), "builds differ")
        # Link the pinned Linux interpreter so a relocatable CPython can find its own standard library.
        venv.EnvBuilder(with_pip=True, symlinks=True).create(clean / "env")
        executable = clean / "env/bin/python"

        def invoke(*args, input=None):
            return subprocess.run([executable, "-I", "-B", *args], input=input, env=env, cwd=clean,
                                  check=True, stdout=subprocess.PIPE, timeout=180).stdout

        absent = "import importlib.util; assert importlib.util.find_spec('asc') is None"
        invoke("-c", absent)
        invoke("-m", "pip", "--isolated", "install", "--no-index", "--no-deps", "--no-compile", str(other))
        # Copy the qualification driver outside the repository. -I drops its directory from sys.path.
        probe = clean / "installed_probe.py"
        shutil.copyfile(__file__, probe)
        smoke = json.loads(invoke(str(probe), "--installed-probe",
                                  input=json.dumps(list(examples()), allow_nan=False).encode("ascii")))
        invoke("-m", "pip", "--isolated", "uninstall", "-y", "atticus-scientific-devkit")
        invoke("-c", absent + "; import importlib.metadata as m; "
               "assert not any(d.metadata['Name']=='atticus-scientific-devkit' for d in m.distributions())")
        # pip can retain empty or compiled cache folders; no installed runtime source or metadata may remain.
        leftovers = [p for p in (clean / "env").rglob("*") if p.is_file() and
                     ("_asc_exact_runtime" in p.parts or p.name.startswith("atticus_scientific_devkit"))]
        require(not leftovers, "uninstall left installed SDK files")
    detector = shutil.which("systemd-detect-virt")
    virtual = (subprocess.run([detector], check=False, capture_output=True, text=True, timeout=5).stdout.strip()
               if detector else "UNKNOWN")
    return {"schema": "ASC-DEVKIT-QUALIFICATION-1", "revision": revision, "wheel": info, "identical_builds": 2,
            "platform": {"distribution": platform.freedesktop_os_release().get("PRETTY_NAME"),
                         "debian_version": Path("/etc/debian_version").read_text().strip()
                             if Path("/etc/debian_version").is_file() else None,
                         "machine": platform.machine(), "kernel": platform.release(), "python": platform.python_version(),
                         "virtualization_observed": virtual, "kvm_device_present": Path("/dev/kvm").exists(),
                         "separate_debian_boot": "NOT_QUALIFIED"},
            "smoke": smoke, "uninstall_checked": True, "release": "UNRELEASED",
            "status": "PASS" if smoke["passed"] else "FAIL"}


if __name__ == "__main__":
    if sys.argv[1:] == ["--installed-probe"]:
        print(json.dumps(installed(json.load(sys.stdin)), sort_keys=True, allow_nan=False))
    else:
        parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--revision", required=True)
        parser.add_argument("--directory", type=Path, required=True)
        args = parser.parse_args()
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        result = qualify(args.revision, args.directory.resolve())
        output = args.directory / "qualification.json"
        output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="ascii")
        print(json.dumps({"status": result["status"], "wheel": result["wheel"], "evidence_sha256":
                          hashlib.sha256(output.read_bytes()).hexdigest()}))
        raise SystemExit(0 if result["status"] == "PASS" else 1)
