"""Qualify the checkout's verifier against registered scientific mutants and identities."""
import argparse
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
import traceback
from unittest.mock import patch

from tools import verify_elliptical_conditioning as active
from tools.conditioning_r41a_reference import load_cases
from tools.conditioning_r41a_registration import check_case, float_rank
from tools.r41a03_invariants import run_cases
from tools.run_conditioning_r41a import observe

ROOT = Path(__file__).resolve().parents[1]
REGISTRATION = "trials/r41a03_adversarial.json"
INPUTS = (
    REGISTRATION, "trials/r41a03_factor_submission_controls.json",
    "tools/qualify_r41a03.py", "tools/r41a03_invariants.py",
    "tools/verify_elliptical_conditioning.py", "tools/run_conditioning_r41a.py",
    "tools/conditioning_r41a_reference.py", "tools/conditioning_r41a_registration.py",
    "trials/conditioning_r41a_v1.json", "trials/elliptical_conditioning_v1.json",
    "asc/elliptical.py", "asc/contracts.py", "asc/numerical_arrays.py",
    "asc/registered_results.py", "asc/statistical_arrays.py",
    "evidence/reusable_components_001/manifest.json",
)


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identity():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()

    revision = git("rev-parse", "HEAD")
    files = {}
    for path in INPUTS:
        data = (ROOT / path).read_bytes()
        blob = git("rev-parse", f"{revision}:{path}")
        require(blob == git("hash-object", "--no-filters", path), f"Uncommitted qualification input: {path}")
        files[path] = {"sha256": digest(data), "git_blob": blob, "bytes": len(data)}
    return {"revision": revision, "tree": git("rev-parse", f"{revision}^{{tree}}"), "inputs": files}


class Captures:
    def __init__(self, registration):
        self.directory = ROOT / registration["source_capture_directory"]
        self.manifest = json.loads((self.directory / "manifest.json").read_bytes())
        self.reads = {}
        for key in ("revision", "tree"):
            expected = registration["source_capture_producer" if key == "revision" else "source_capture_tree"]
            require(self.manifest[key] == expected, f"Unexpected capture manifest {key}")

    def get(self, op):
        name = op + ".json"
        data = (self.directory / name).read_bytes()
        receipt = {"bytes": len(data), "sha256": digest(data)}
        require(receipt == self.manifest["captures"][name], f"Changed original capture: {name}")
        envelope = json.loads(data)
        require(envelope["operation"] == op and envelope["status"] == "PASS", "Original capture disposition")
        require(all(envelope["source"][k] == self.manifest[k] for k in ("revision", "tree")),
                "Original capture source differs")
        self.reads[name] = receipt
        return envelope["result"]


def underflow(row, result, captures, spec):
    case = next(c for c in load_cases() if c["id"] == row["baseline"])
    actual, parent = observe(case)
    require(parent["status"] == "ACCEPT", "Original tiny parent was refused")
    check_case(case, actual)
    result["control_status"] = "PASS"
    api = row["id"].removeprefix("underflow_")
    reference = case["expected"]["result"]["scatter"][0][0]
    faulty = 1e-200
    result["witness"] = {"target": reference, "historical": faulty,
                         "relative_error": float(abs(Fraction(faulty) / Fraction(reference) - 1)),
                         "rank_distance": abs(float_rank(faulty) - float_rank(reference)),
                         "observed_correct_variance": actual[api]["result"]["scatter"][0][0]}
    require(reference == 7.5e-201 and result["witness"]["rank_distance"] > 8 and
            result["witness"]["relative_error"] > 5e-13, "Unresolved historical underflow witness")
    changed = deepcopy(actual)
    for key in ("schur", "scatter", "covariance"):
        if key in changed[api]["result"]:
            changed[api]["result"][key] = [[faulty]]
    return lambda: check_case(case, changed)


def change_factor(lower, name):
    lower = deepcopy(lower)
    if name == "factor_normalization":
        lower[0][0] *= 2
    elif name == "factor_orientation":
        lower = list(map(list, zip(*lower, strict=True)))
    elif name == "factor_offdiagonal_sign":
        lower[1][0] *= -1
    else:
        raise ValueError(f"Unknown factor mutation: {name}")
    return lower


def verify_corrupted_capture(report, op, sample, diagnostic, result):
    """Pass producer-side sample corruption to the unpatched, full shard verifier."""
    mutant = deepcopy(report)
    chunk = mutant["chunks"][0]
    dimension = len(sample)
    chunk["samples"]["values"][:dimension] = sample
    chunk["sha256"] = active.binding({k: v for k, v in chunk.items() if k != "sha256"})
    control_chunk = report["chunks"][0]
    details = {
        "status": "FAIL", "operation": op, "chunk": 0, "row": 0,
        "original_chunk_digest": control_chunk["sha256"], "mutant_chunk_digest": chunk["sha256"],
        "original_result_digest": active.binding(report), "mutant_result_digest": active.binding(mutant),
        "source_uniforms_digest": active.binding(chunk["source_uniforms"]),
        "all_other_rows_digest": active.binding(chunk["samples"]["values"][dimension:]),
        "expected_diagnostic": diagnostic,
    }
    result["producer_sample_mutation"] = details
    require(chunk["sha256"] != control_chunk["sha256"], "Changed sample did not change chunk digest")
    require(chunk["source_uniforms"] == control_chunk["source_uniforms"] and
            chunk["samples"]["values"][dimension:] == control_chunk["samples"]["values"][dimension:] and
            mutant["chunks"][1:] == report["chunks"][1:], "Unregistered capture data changed")
    try:
        active.verify(mutant, op)
    except ValueError as exc:
        details.update(observed_diagnostic=str(exc), exception_type=type(exc).__name__)
        require(str(exc) == diagnostic, "Producer sample mutation failed with an unrelated diagnostic")
    else:
        details["observed_diagnostic"] = "MUTANT_ACCEPTED"
        raise AssertionError("Active verifier accepted the producer-side sample mutation")
    details["status"] = "PASS"


def factor(row, result, captures, spec):
    op, name = row["baseline"], row["id"]
    report = captures.get(op)
    result["control"] = active.verify(report, op)
    require(result["control"]["status"] == "PASS", "Original factor control failed")
    result["control_status"] = "PASS"
    original = active._reference_lower
    case = spec["cases"][report["case"]]
    lower = original(case["scatter"])
    altered = change_factor(lower, name)
    chunk = report["chunks"][0]
    uniforms = chunk["source_uniforms"]["values"][:case["consumed_per_row"]]
    captured = chunk["samples"]["values"][:case["dimension"]]
    expected = active._transform(uniforms, case, altered)
    tol = spec["tolerances"]
    rejected_axes = [i for i, (x, y) in enumerate(zip(captured, expected, strict=True))
                     if not math.isclose(x, y, rel_tol=tol["sample_relative"], abs_tol=tol["sample_absolute"])]
    residual = max(abs(math.fsum(u*v for u, v in zip(a, b, strict=True)) - case["scatter"][i][j])
                   for i, a in enumerate(altered) for j, b in enumerate(altered))
    result["witness"] = {"original_factor": lower, "mutant_factor": altered, "first_uniforms": uniforms,
                         "original_sample": captured, "mutant_sample": expected, "outside_tolerance_axes": rejected_axes,
                         "max_sample_error": max(abs(x-y) for x, y in zip(captured, expected, strict=True)),
                         "max_reconstruction_residual": residual}
    require(bool(rejected_axes) and residual > 0, "Unresolved factor mutation witness")
    verify_corrupted_capture(report, op, expected, row["expected_diagnostic"], result)

    def check():
        with patch.object(active, "_reference_lower", lambda matrix: change_factor(original(matrix), name)):
            return active.verify(report, op)
    return check


def law(row, result, captures, spec):
    op, name = row["baseline"], row["id"]
    report = captures.get(op)
    result["control"] = active.verify(report, op)
    require(result["control"]["status"] == "PASS", "Original law control failed")
    result["control_status"] = "PASS"
    if name == "student_covariance_as_scatter":
        original = report["scatter"]
        report["scatter"] = deepcopy(report["covariance"])
        require(original != report["scatter"] and report["scatter"][0][0] == 1.5*original[0][0],
                "Unresolved Student scatter/covariance witness")
        result["witness"] = {"original_scatter": original, "substituted_covariance": report["scatter"]}
    elif name == "wrong_conditional_df":
        require(report["df"] == 7, "Unresolved scalar conditioning df")
        report["df"] = 6
        result["witness"] = {"parent_df": 6, "original_conditional_df": 7, "mutant_conditional_df": 6}
    elif name == "omit_mahalanobis":
        schur = [[0.75, -0.375], [-0.375, 0.9375]]
        original = report["scatter"]
        report["scatter"] = [[float(Fraction(v)*6/7) for v in r] for r in schur]
        require(original == [[float(Fraction(v)*10/7) for v in r] for r in schur],
                "Unresolved conditional Student scale")
        result["witness"] = {"squared_standardized_innovation": 4, "original_multiplier": "10/7",
                             "mutant_multiplier": "6/7", "original_scatter": original, "mutant_scatter": report["scatter"]}
    elif name == "indefinite_rounded_covariance":
        a, b, c = map(float.fromhex, ("0x1.fffffffffffecp-1", "0x1.fffffffffffedp-1", "0x1.fffffffffffefp-1"))
        x, y, z = 3*a, 3*b, 3*c
        source_det = Fraction(a)*Fraction(c) - Fraction(b)**2
        rounded_det = Fraction(x)*Fraction(z) - Fraction(y)**2
        require(source_det > 0 > rounded_det, "Rounded covariance did not lose positive semidefiniteness")
        report["covariance"] = [[x, y], [y, z]]
        result["witness"] = {"retained_scatter": [[a, b], [b, c]], "rounded_covariance": report["covariance"],
                             "exact_scatter_det": str(source_det), "exact_rounded_covariance_det": str(rounded_det)}
    elif name == "nonfinite_scatter":
        previous = report["scatter"][0][0]
        report["scatter"][0][0] = math.nan
        result["witness"] = {"index": [0, 0], "previous": previous, "mutant": "NaN",
                             "finite": math.isfinite(report["scatter"][0][0])}
    else:
        raise ValueError(f"Unknown law mutation: {name}")
    return lambda: active.verify(report, op)


def sign_count(row, result, captures, spec):
    samples = []
    for shard in range(8):
        op = f"elliptic_g3_{shard}"
        samples.extend(active._rows(captures.get(op), op, spec))
    checks = active._case_checks("g3", samples, spec)
    original = next(c for c in checks if c["test"] == "sign_0_1")
    require(all(c["pass"] for c in checks) and len(samples) == 1536 and original["inclusive"] == [953, 1093],
            "Original Gaussian distribution control failed")
    result["control_status"] = "PASS"
    mutated = [[-sample[0], *sample[1:]] for sample in samples]
    observed = next(c for c in active._case_checks("g3", mutated, spec) if c["test"] == "sign_0_1")
    result["witness"] = {"rows": len(samples), "original": original, "mutant": observed}
    require(observed["observed"] == len(samples) - original["observed"], "Sign agreement counts did not complement")

    def check():
        lo, hi = observed["inclusive"]
        if not observed["pass"] and not lo <= observed["observed"] <= hi:
            raise ValueError("sign_0_1 outside registered inclusive bounds")
    return check


def mutation(row, captures, spec):
    name = row["id"]
    result = {"id": name, "call": row["call"], "baseline": row["baseline"], "status": "FAIL",
              "control_status": "PENDING", "expected_diagnostic": row["expected_diagnostic"]}
    try:
        if name.startswith("underflow_"):
            method = underflow
        elif name.startswith("factor_"):
            method = factor
        elif name == "signed_pair_statistic":
            method = sign_count
        else:
            method = law
        check = method(row, result, captures, spec)
        try:
            check()
        except ValueError as exc:
            result["observed_diagnostic"] = str(exc)
            result["exception_type"] = type(exc).__name__
            if result["control_status"] == "PASS" and str(exc) == row["expected_diagnostic"]:
                result["status"] = "PASS"
            else:
                result["traceback"] = traceback.format_exc()
        else:
            result["observed_diagnostic"] = "MUTANT_ACCEPTED"
    except Exception as exc:
        result.update(observed_diagnostic=str(exc), exception_type=type(exc).__name__,
                      traceback=traceback.format_exc())
    return result


def run():
    receipt = {"schema": "ASC-R41A03-ADVERSARIAL-RECEIPT-1", "status": "FAIL",
               "interpreter": platform.python_version(), "verifier": active.VERIFIER,
               "execution": "Local scientific qualification using archived R40 outputs and fresh developer conditioning calls",
               "mutations": {}, "invariants": {}}
    try:
        receipt["source"] = identity()
        reg = json.loads((ROOT / REGISTRATION).read_bytes())
        captures = Captures(reg)
        receipt["captures_read"] = captures.reads
        spec = active._spec()
        for row in reg["mutations"]:
            require(row["id"] not in receipt["mutations"], "Duplicate registered mutation")
            receipt["mutations"][row["id"]] = mutation(row, captures, spec)
        invariants = receipt["invariants"] = run_cases()
        require(list(invariants) == [row["id"] for row in reg["invariants"]], "Incomplete registered invariants")
        rows = list(receipt["mutations"].values())
        receipt["counts"] = {
            "mutations": len(rows), "mathematical_refusals": sum(r["status"] == "PASS" for r in rows),
            "invariant_groups": len(invariants), "invariant_groups_passed": sum(r["status"] == "PASS" for r in invariants.values()),
        }
        if rows and invariants and all(r["status"] == "PASS" for r in [*rows, *invariants.values()]):
            receipt["status"] = "PASS"
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    receipt = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(receipt, output, sort_keys=True, allow_nan=False, indent=2)
        output.write("\n")
    print(receipt["status"], args.output)
    return int(receipt["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(main())
