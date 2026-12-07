"""Verify the actual interpreter against ASC's pinned development target."""
import json
import platform
import struct
import sys
import sysconfig

from validate_state import load, ROOT

def observed_runtime():
    """Return the current interpreter, release, architecture and build type."""
    return {
        "implementation": platform.python_implementation(),
        "version": platform.python_version(),
        "release_level": sys.version_info.releaselevel,
        "architecture": "x64" if struct.calcsize("P") == 8 and platform.machine().lower() in {"amd64", "x86_64"} else platform.machine().lower(),
        "free_threaded": sysconfig.get_config_var("Py_GIL_DISABLED") not in (None, 0, "0", "", False),
    }

def verify_runtime(observed, target):
    """Reject any mismatch; return observed fields only after exact match."""
    expected = {
        "implementation": target["implementation"],
        "version": target["development_target"],
        "release_level": target["release_level"],
        "architecture": target["architecture"],
        "free_threaded": target["free_threaded"],
    }
    for key, value in expected.items():
        if key not in observed or type(observed[key]) is not type(value) or observed[key] != value:
            raise ValueError(f"Runtime mismatch: {key}, expected {value!r}, observed {observed.get(key)!r}")
    return {"status": "PASS", **observed, "dependency_compatibility": "NOT_VERIFIED"}

if __name__ == "__main__":
    target = load("runtime.json")
    if (ROOT / ".python-version").read_text(encoding="utf-8").strip() != target["development_target"]:
        raise ValueError("Runtime pin mismatch")
    print(json.dumps(verify_runtime(observed_runtime(), target), sort_keys=True))
