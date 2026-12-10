"""Measure the B03 erfc control without supplying values to either scientific verifier."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.r41_diag_environment import binary_identity, libm_erfc, linux_libraries
from tools.r41_dkw_trace import binary, reference_erfc

CONTROL = ROOT / "trials/r41_reference_erfc_control.json"
FIXTURE = ROOT / "trials/elliptical_conditioning_v1.json"
CAPTURES = ROOT / "evidence/reusable_components_001"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def bound_json(path, expected_sha256):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected_sha256, "Source fingerprint differs: " + path.name)
    return json.loads(raw)


def measure(control, instance):
    """Recover the original argument from its frozen sample, then call Python and C independently."""
    if instance:
        from tools.r41_reference_identity import verify_runtime
        identity = verify_runtime(instance)
        require(identity["status"] == "PASS", "Unqualified reference process")
    fixture = bound_json(FIXTURE, control["fixture_sha256"])
    shard = bound_json(CAPTURES / (control["shard"] + ".json"), control["shard_sha256"])
    law = fixture["cases"][control["case"]]
    i = control["coordinate"]
    rows = shard["result"]["chunks"][control["chunk"]]["samples"]
    sample = rows["values"][rows["shape"][1] * control["row_in_chunk"] + i]
    standardized = (sample - law["location"][i]) / math.sqrt(law["scatter"][i][i])
    argument = -standardized / math.sqrt(2)
    require(binary(argument)["bits"] == control["argument_bits"], "Recovered erfc argument differs")
    python_value = binary(math.erfc(argument))
    direct = libm_erfc(argument)
    libraries = linux_libraries()
    require(direct["status"] == "OBSERVED" and direct["value"]["bits"] == python_value["bits"],
            "Direct C and Python erfc differ or C call unavailable")
    require(libraries["libm_erfc_provider"]["sha256"] == direct["provider"]["sha256"],
            "Resolved erfc provider differs between observations")
    fingerprint = {
        "os_id": platform.freedesktop_os_release()["ID"], "architecture": platform.machine(),
        "glibc_version": libraries["libc_runtime_version"], "libc_sha256": libraries["libc"]["sha256"],
        "libm_sha256": direct["provider"]["sha256"], "rounding_code": libraries["rounding_code"],
        "python_release": platform.python_version(),
        "running_executable_sha256": binary_identity("/proc/self/exe")["sha256"],
        "math_extension_sha256": binary_identity(math.__file__)["sha256"],
    }
    result = {"sample": binary(sample), "argument": binary(argument), "math_erfc": python_value,
              "direct_c_erfc": direct, "fingerprint": fingerprint,
              "os_id_source": "launcher host /etc/os-release",
              "executable_observation": "/proc/self/exe (may be the explicit ELF loader)"}
    if instance:
        after = verify_runtime(instance)
        require(after["status"] == "PASS" and identity["fingerprint_sha256"] == after["fingerprint_sha256"],
                "Reference process identity changed across control")
        result["reference_fingerprint_sha256"] = after["fingerprint_sha256"]
    return result


def probe_accuracy(instance):
    """Return this host's measured controls and the independent accuracy determination."""
    from tools.r41_reference_runtime import reference_worker_command
    control_bytes = CONTROL.read_bytes()
    control = json.loads(control_bytes)
    path = str(Path(__file__).resolve())
    argv = ["-I", "-B", "-S", path, "--measure"]
    receipt = {
        "schema": "ASC-R41-B04-NUMERICAL-ACCURACY-1", "status": "FAIL",
        "execution_class": "ERFC_CONTROL_AT_REGISTERED_INPUT",
        "control_sha256": hashlib.sha256(control_bytes).hexdigest(),
        "b03_causal_sha256": control["b03_causal_sha256"],
        "b03_checkpoint_sha256": control["b03_checkpoint_sha256"],
        "source_revision": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
        "source_tree": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], text=True).strip(),
        "PLATFORM_EQUIVALENCE": "DEFERRED",
    }
    try:
        instance = Path(instance).resolve()
        commands = (("reference", reference_worker_command(instance, [*argv, "--instance", str(instance)])),
                    ("native", [sys.executable, *argv]))
        for name, command in commands:
            proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            if proc.returncode:
                receipt[name + "_stderr"] = proc.stderr
                raise ValueError(f"{name} control exited {proc.returncode}")
            receipt[name] = json.loads(proc.stdout)
        profiles = control["native_profiles"]
        native = receipt["native"]
        matched = [name for name, profile in profiles.items()
                   if all(native["fingerprint"][key] == value for key, value in profile.items()
                          if key != "erfc_bits")]
        require(len(matched) == 1, "Native B03 runtime identity unrecognized for control")
        name = matched[0]
        native["registered_profile"] = name
        require(native["math_erfc"]["bits"] == profiles[name]["erfc_bits"], "Native registered output differs")
        if os.getenv("GITHUB_ACTIONS") == "true":
            require(name == "ubuntu_b03", "Hosted numerical gate did not observe the registered Ubuntu profile")
        historical = receipt["reference"]["math_erfc"]
        require(historical["bits"] == profiles["debian_b03"]["erfc_bits"], "Historical reference control differs")
        argument = struct.unpack(">d", bytes.fromhex(control["argument_bits"]))[0]
        reference = reference_erfc(argument)
        mpfr = control["retained_independent_mpfr"]
        require(mpfr["input"]["bits"] == control["argument_bits"] and
                reference["correctly_rounded"]["bits"] == mpfr["binary64_nearest_ties_even"]["bits"],
                "Independent enclosures disagree on binary64 rounding")
        correct = reference["correctly_rounded"]["bits"]
        require(correct == profiles["ubuntu_b03"]["erfc_bits"], "Ubuntu erfc differs from independent rounding")
        signed_ulp = int(historical["bits"], 16) - int(correct, 16)
        require(signed_ulp == -1, "Historical and accuracy control distinction changed")
        receipt["registered_divergence"] = {
            "status": "PASS" if name == "ubuntu_b03" else "ONE_REGISTERED_OUTPUT_OBSERVED",
            "observed_distinct_outputs": len({native["math_erfc"]["bits"], historical["bits"]}),
            "native_profile": name,
        }
        receipt["numerical_accuracy"] = {"status": "PASS", "scope": "erfc at the registered binary64 argument",
                                         "new_rational_enclosure": reference, "retained_b03_mpfr": mpfr,
                                         "historical_signed_ulp_from_correct_rounding": signed_ulp}
        receipt["status"] = "PASS"
    except (KeyError, OSError, ValueError) as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
    return receipt


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--measure", required=True, action="store_true")
    cli.add_argument("--instance", type=Path)
    options = cli.parse_args()
    print(json.dumps(measure(json.loads(CONTROL.read_bytes()), options.instance),
                     sort_keys=True, allow_nan=False))
