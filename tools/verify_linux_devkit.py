"""Replay a bounded exact SDK packaging report against its immutable sources and example values."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from asc.contracts import unique_object
from asc.local import make_request, verify_result
from build_linux_devkit import build, from_commit
from run_local_math_examples import examples


def verify(report, revision):
    """Rebuild the wheel and recheck each serialized request, output, source digest and resource record."""
    def need(ok, message):
        if not ok:
            raise ValueError(message)

    need(report["schema"] == "ASC-DEVKIT-QUALIFICATION-1" and report["revision"] == revision
         and report["status"] == "PASS" and report["release"] == "UNRELEASED"
         and report["uninstall_checked"] is True and type(report["identical_builds"]) is int
         and report["identical_builds"] == 2, "qualification identity/disposition")
    with tempfile.TemporaryDirectory() as tmp:
        _, wheel = build(revision, Path(tmp))
    need(wheel == report["wheel"], "rebuilt wheel differs")
    host = report["platform"]
    need(host["machine"] == "x86_64" and host["python"] == "3.14.10" and
         host["separate_debian_boot"] == "NOT_QUALIFIED", "host qualification scope")
    smoke = report["smoke"]
    fixtures = list(examples())
    need(smoke["passed"] is True and smoke["import_inside_venv"] is True and
         smoke["catalog"] == len({name for name, _, _, _ in fixtures}) and
         len(smoke["cases"]) == len(fixtures), "installed contract coverage")
    need(smoke["cli"].keys() == {"success", "replay", "malformed", "zero_divisor", "held_profile"} and
         all(result is True for result in smoke["cli"].values()), "CLI dispositions")
    sources = from_commit(revision)
    for (name, rev, args, expected), row in zip(fixtures, smoke["cases"], strict=True):
        payload = make_request(name, args, capability_revision=rev)
        receipt = row["receipt"]
        need(row["id"] == name and row["revision"] == rev and row["request"].encode("ascii") == payload
             and row["passed"] is True and row["malformed"] == "REJECTED" and row["expected"] == expected,
             "example binding")
        audit = verify_result(payload, receipt)
        need(audit == row["audit"] and audit["byte_binding"] == "MATCH" and audit["mathematical"] == "PASS"
             and receipt["output"] == expected and receipt["status"] == "SUCCESS" and receipt["code"] is None,
             "exact output/replay")
        expected_paths = {"asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py", "asc/dev_worker_child.py",
                          "asc/dev_worker.py", "asc/evidence.py", "asc/registry.py", "asc/resources.py",
                          "state/resource_policy.json", ".python-version", "asc/local_kernel.py", "asc/dev_matrix.py",
                          "asc/dev_matrix_check.py", "asc/dev_polynomial.py", "asc/dev_definite_integral.py",
                          "state/local_capabilities.json"}
        measured = receipt["identity"]["sources"]
        need(set(measured) == expected_paths and
             all(hashlib.sha256(sources[path]).hexdigest() == measured[path] for path in expected_paths),
             "installed worker source closure")
        usage = receipt["usage"]
        memory = json.loads(payload)["limits"]["memory_bytes"]
        need(receipt["controls"] == {"environment_keys": [], "filesystem": "DENIED", "network": "DENIED",
             "memory_bytes": memory, "no_new_privs": True, "parent_death_signal": "SIGKILL",
             "process_creation": "DENIED", "seccomp": "x86_64-allowlist-v1"} and usage["exit_code"] == 0
             and 0 < usage["peak_rss_bytes"] <= memory and usage["wall_ns"] > 0
             and usage["stderr_bytes"] == 0 and 0 < usage["stdout_bytes"] <= 65536, "process controls")
    return {"status": "PASS", "contracts": len(fixtures), "wheel_sha256": wheel["sha256"],
            "execution_authenticity_on_replay": "UNKNOWN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    if not 0 < args.report.stat().st_size <= 512 * 1024:
        parser.exit(1, "qualification report size out of bounds\n")
    try:
        record = json.loads(args.report.read_bytes(), object_pairs_hook=unique_object)
        print(json.dumps(verify(record, args.revision), sort_keys=True))
    except (ValueError, KeyError, TypeError) as exc:
        parser.exit(1, str(exc) + "\n")
