"""Offline mathematical replay of one pinned, fixed-fixture NumPy F1 report."""
import argparse
from fractions import Fraction
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.contracts import unique_object
from trials import numerical_f1 as f1


REPORT_LIMIT = 256 * 1024
LOCK = "requirements/numerical-f1-linux-x86_64.txt"
PROOF = "evidence/numerical_f1_001/pypi_provenance.json"
SOURCE_FILES = {LOCK, PROOF, "tools/run_numerical_f1.py", "trials/numerical_f1.py",
                "tools/check_runtime.py", "tools/validate_state.py", "state/runtime.json"}
REPLAY_CODE = ("trials/numerical_f1.py", "asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py",
               "asc/evidence.py", "asc/dev_matrix.py", "asc/dev_matrix_check.py")
WHEEL = "numpy-2.5.5-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
DIGEST = "c48960d420e90cf305cb1fde0d4e6082cc90512cda87a9acf0b6e04e91cf4abe"
BUNDLE = "aa32f4377b8fbd127376e04a23c79b84e405a35e13083868da13f89ba9dc646b"
NOTICES = "7e8a10e6e8dd8c2f3371f02d4d641cab84537f4f306d6866888a5ab613ff6d7c"
BLAS = "libscipy_openblas64_-4b78795a.so"


def need(condition, message):
    if not condition:
        raise ValueError(message)


def shape(value, fields):
    need(type(value) is dict and set(value) == set(fields.split()), "unexpected report fields: " + fields)


def count(value, high=2**63-1):
    return type(value) is int and 0 < value <= high


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


@lru_cache(maxsize=4)
def source_manifest(root, revision):
    """Hash the producer's fixed paths as immutable Git blobs without loading their code."""
    need(type(revision) is str and re.fullmatch(r"[0-9a-f]{40}", revision), "expected full Git revision")
    def git(*args, data=None):
        return subprocess.check_output(["git", "-C", str(root), *args], input=data, stderr=subprocess.DEVNULL, timeout=30)
    need(git("cat-file", "-t", revision) == b"commit\n", "source revision is not a commit")
    listing = git("ls-tree", "-r", "-z", revision, "--", "asc", *sorted(SOURCE_FILES))
    blobs = {}
    for entry in listing.split(b"\x00"):
        if not entry:
            continue
        meta, name = entry.decode("utf-8").split("\t", 1)
        if name in SOURCE_FILES or re.fullmatch(r"asc/[a-zA-Z0-9_]+\.py", name):
            mode, kind, oid = meta.split()
            need(mode in ("100644", "100755") and kind == "blob", "unexpected source entry")
            blobs[name] = oid
    need(SOURCE_FILES <= blobs.keys() and set(REPLAY_CODE) <= blobs.keys(), "incomplete source checkout")
    objects = io.BytesIO(git("cat-file", "--batch", data="".join(v+"\n" for v in blobs.values()).encode()))
    hashes = {}
    for name, oid in blobs.items():
        header = objects.readline().decode("ascii").split()
        need(len(header) == 3 and header[:2] == [oid, "blob"], "missing source blob")
        data = objects.read(int(header[2]))
        need(objects.read(1) == b"\n", "truncated source")
        hashes[name] = digest(data)
        if name == LOCK:
            lines = [s.strip() for s in data.decode("ascii").splitlines() if s.strip() and not s.startswith("#")]
            need(lines == ["numpy==2.5.5 --hash=sha256:" + DIGEST], "artifact differs from source lock")
    need(hashes[PROOF] == BUNDLE, "publisher bundle digest")
    return hashes


def check_binding(report, revision, source_root):
    src = report["source"]
    shape(src, "revision sha256 recorded_inputs_clean")
    need(src["recorded_inputs_clean"] is True and src["revision"] == revision, "unexpected producer revision or dirty sources")
    manifest = source_manifest(source_root, revision)
    need(src["sha256"] == manifest, "producer source set or SHA-256 differs from the Git commit")
    for path in REPLAY_CODE:
        need(digest((ROOT / path).read_bytes().replace(b"\r\n", b"\n")) == manifest[path], "replay code differs: " + path)
    art = report["artifact"]
    shape(art, "filename bytes sha256 source_url abi_tags license_expression license_files license_inventory_sha256 "
               "required_python_distributions bundled_native_libraries")
    need(art["filename"] == WHEEL and art["sha256"] == DIGEST and type(art["bytes"]) is int and art["bytes"] == 15718051
         and art["source_url"] == "https://files.pythonhosted.org/packages/a4/1f/fcdce1061fba2bfb2e9bfda01fbd8132d5f7522a4f7c8e2b2f629d54ee38/" + WHEEL
         and report["publisher_bundle_sha256"] == BUNDLE and art["required_python_distributions"] == []
         and art["bundled_native_libraries"] == ["numpy.libs/" + BLAS]
         and art["abi_tags"] == ["cp314-cp314-manylinux_2_27_x86_64", "cp314-cp314-manylinux_2_28_x86_64"]
         and art["license_expression"] == "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"
         and art["license_inventory_sha256"] == digest(canonical(art["license_files"])) == NOTICES, "locked wheel or notice inventory")


def fraction_text(text):
    need(type(text) is str and len(text) <= 2048, "invalid exact metric")
    value = Fraction(text)
    need(str(value) == text, "noncanonical exact metric")
    return value


def residual_record(req, vector):
    n = len(vector)
    a = req["a"]["values"]
    rows = [a[i:i+n] for i in range(0, len(a), n)]
    norm, scale = f1.residual(rows, req["b"]["values"], vector)
    limit = f1.unpack_tolerance(req["atol"]) + f1.unpack_tolerance(req["rtol"])*scale
    return {"norm_inf_exact": str(norm), "scale_exact": str(scale), "limit_exact": str(limit),
            "backward_error_exact": str(norm / scale if scale else 0)}, norm <= limit


def check_case(case, name, req, status, analytic):
    fields = "case expected_status passed status execution residual_check"
    measured = status in ("OK", "LINALG_ERROR", "ILL_CONDITIONED", "RESIDUAL")
    if measured:
        fields += " solve_and_condition_wall_ns"
    if status in ("OK", "ILL_CONDITIONED", "RESIDUAL"):
        fields += " condition_inf"
    if status in ("OK", "RESIDUAL"):
        fields += " residual residual_verification_wall_ns"
    if status == "OK":
        fields += " result reference reference_verification_wall_ns"
    shape(case, fields)
    need(case["case"] == name and case["expected_status"] == case["status"] == status and case["passed"] is True,
         "fixture name, status or pass flag")
    execution = "REJECTED" if status == "LINALG_ERROR" else "PASS" if measured else "NOT_RUN"
    check = "PASS" if status == "OK" else "FAIL" if status == "RESIDUAL" else "NOT_RUN"
    need(case["execution"] == execution and case["residual_check"] == check, "execution or residual state")
    if not measured:
        try:
            if set(req) != {"a", "b", "atol", "rtol"}:
                raise f1.Rejected("REQUEST")
            a_shape, _ = f1.unpack_array(req["a"], 2)
            b_shape, _ = f1.unpack_array(req["b"], 1)
            if a_shape[0] != a_shape[1] or b_shape != a_shape[:1]:
                raise f1.Rejected("SHAPE")
            f1.unpack_tolerance(req["atol"])
            f1.unpack_tolerance(req["rtol"])
        except f1.Rejected as exc:
            need(str(exc) == status, "input rejection disagrees with bounded contract")
        else:
            raise ValueError("valid input labelled rejected before execution")
    if status == "LINALG_ERROR":
        a, b, c, d = req["a"]["values"]
        need(a*d == b*c, "singular fixture determinant")
    for key in case:
        if key.endswith("_wall_ns"):
            need(count(case[key]), "invalid fixture duration")
    if "condition_inf" in case:
        cond = case["condition_inf"]
        shape(cond, "dtype value")
        # The diagonal fixture has condition 2^40. The triangular four-by-four
        # has max row sums 4 and 11/6 for A and its inverse. The 2x2 has 4 and 4/5.
        exact = {"min_shape": 1, "max_shape": 22/3, "conditioning": 2**40}.get(name, 16/5)
        need(cond["dtype"] == "float64" and type(cond["value"]) is float and math.isclose(cond["value"], exact, rel_tol=1e-14)
             and (cond["value"] > f1.MAX_CONDITION) == (status == "ILL_CONDITIONED"), "condition estimate")
    if status == "OK":
        ref = f1.check_reference(req, case["result"], analytic)
        need(ref["forward_check"] == "PASS" and ref["asc_exact_solve_verified"] is True
             and canonical(case["reference"]) == canonical(ref), "analytic forward error or exact ASC solve")
        residual, passed = residual_record(req, case["result"]["values"])
        need(passed and case["residual"] == residual, "exact residual, scale, backward error or tolerance")
    if status == "RESIDUAL":
        # The rejected vector is absent. This system's unique solution contains
        # fifths, which no finite binary64 point can represent with zero residual.
        residual = case["residual"]
        shape(residual, "norm_inf_exact scale_exact limit_exact backward_error_exact")
        norm, scale, limit, backward = (fraction_text(residual[k]) for k in
                                        ("norm_inf_exact", "scale_exact", "limit_exact", "backward_error_exact"))
        a, b, c, d = req["a"]["values"]
        h, j = req["b"]["values"]
        coordinate = Fraction(d*h - b*j, a*d - b*c)
        need(coordinate.denominator & (coordinate.denominator - 1) and
             f1.unpack_tolerance(req["atol"]) == f1.unpack_tolerance(req["rtol"]) == limit == 0,
             "zero tolerance rejection lacks a non-dyadic exact solution")
        need(0 < norm <= scale and scale >= 1 and backward == norm/scale, "inconsistent rejected residual metrics")


def verify_report(report, *, expected_revision, source_root=ROOT):
    """Return a mathematical replay verdict. Host execution and timing remain independently unattested."""
    result = {"status": "INVALID", "analytic_correctness": "NOT_VERIFIED", "execution_authenticity": "UNKNOWN",
              "native_resource_enforcement": "UNKNOWN", "rejected_vector_replay": "UNAVAILABLE", "errors": []}
    try:
        shape(report, "schema source runtime glibc artifact publisher_bundle_sha256 limits native_process_wall_ns trial")
        need(report["schema"] == "ASC-NUMERICAL-F1-RECEIPT-1", "unknown report version")
        check_binding(report, expected_revision, Path(source_root).resolve())
        runtime = {"implementation": "CPython", "version": "3.14.10", "architecture": "x64", "release_level": "final",
                   "free_threaded": False, "status": "PASS", "dependency_compatibility": "NOT_VERIFIED"}
        need(canonical(runtime) == canonical(report["runtime"]), "runtime contract")
        glibc = report["glibc"]
        need(type(glibc) is str and re.fullmatch(r"\d{1,3}\.\d{1,3}(?:\.\d{1,3})?", glibc)
             and tuple(map(int, glibc.split(".")[:2])) >= (2, 27), "glibc support floor")
        need(canonical(report["limits"]) == canonical({"cpu_seconds": 10, "address_space_bytes": 536870912, "wall_seconds": 25,
             "regular_file_bytes": 65536, "blas_threads_requested": 1}), "trial limits")
        trial = report["trial"]
        shape(trial, "trial status cases wrong_vector_rejected_by_residual_and_forward_checks numpy_version blas "
                     "mapped_shared_object_basenames linux_threads_after_solve openblas_threads_observed trial_wall_ns "
                     "trial_cpu_ns peak_rss_kib physical_consistency empirical_confirmation production_admission untrusted_execution")
        need(trial["trial"] == "ASC-F1-DENSE-SOLVE-1" and trial["status"] == "PASS" and trial["numpy_version"] == "2.5.5"
             and trial["physical_consistency"] == trial["empirical_confirmation"] == "NOT_APPLICABLE"
             and trial["production_admission"] == trial["untrusted_execution"] == "HOLD", "trial or admission scope")
        need(count(trial["linux_threads_after_solve"], 1) and count(trial["openblas_threads_observed"], 1)
             and count(trial["trial_cpu_ns"], 10_000_000_000) and count(report["native_process_wall_ns"]) and count(trial["peak_rss_kib"])
             and count(trial["trial_wall_ns"], report["native_process_wall_ns"]), "inconsistent host observations")
        blas = trial["blas"]
        need(blas == {"name": "scipy-openblas", "version": "0.3.34.237.2",
                      "configuration": "OpenBLAS 0.3.34.237.2  USE64BITINT DYNAMIC_ARCH NO_AFFINITY Haswell MAX_THREADS=64"},
             "BLAS build metadata")
        maps = trial["mapped_shared_object_basenames"]
        need(type(maps) is list and 1 <= len(maps) <= 512 and all(type(n) is str and len(n) <= 256 and
             re.fullmatch(r"[A-Za-z0-9_+.\-]+\.so(?:\.[A-Za-z0-9_.\-]+)?", n) for n in maps)
             and maps == sorted(set(maps)) and BLAS in maps,
             "native library observations")
        fixtures = list(f1.fixtures())
        need(type(trial["cases"]) is list and len(trial["cases"]) == len(fixtures) == 21, "closed fixture coverage")
        measured_ns = 0
        for case, (name, req, status, analytic) in zip(trial["cases"], fixtures):
            try:
                check_case(case, name, req, status, analytic)
                measured_ns += sum(value for key, value in case.items() if key.endswith("_wall_ns"))
            except (ValueError, KeyError, TypeError, OverflowError, ZeroDivisionError) as exc:
                raise ValueError(name + ": " + str(exc)) from exc
        need(measured_ns <= trial["trial_wall_ns"], "sequential fixture timings exceed measured trial wall time")
        req, analytic = fixtures[0][1], fixtures[0][3]
        ref = f1.check_reference(req, f1.array([2], [0.0, 0.0]), analytic)
        need(trial["wrong_vector_rejected_by_residual_and_forward_checks"] is True and ref["forward_check"] == "FAIL"
             and not residual_record(req, [0.0, 0.0])[1], "wrong-vector control")
        result.update(status="VERIFIED", analytic_correctness="PASS", successful_vectors=6, expected_rejections=15,
                      producer_revision=expected_revision)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError,
            ZeroDivisionError, subprocess.SubprocessError) as exc:
        result["errors"].append(str(exc))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", type=Path)
    parser.add_argument("--revision", required=True, help="expected full producer Git commit")
    parser.add_argument("--source-root", type=Path, default=ROOT, help="trusted Git checkout containing the producer commit")
    args = parser.parse_args(argv)
    try:
        with args.report.open("rb") as stream:
            data = stream.read(REPORT_LIMIT + 1)
        need(0 < len(data) <= REPORT_LIMIT, "empty or oversized report")
        def reject_numeric_constant(value):
            raise ValueError("nonfinite JSON constant")
        report = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_numeric_constant)
        result = verify_report(report, expected_revision=args.revision, source_root=args.source_root)
        result["report_sha256"] = digest(data)
    except (OSError, ValueError, RecursionError) as exc:
        result = {"status": "INVALID", "errors": [str(exc)]}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return int(result["status"] != "VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
