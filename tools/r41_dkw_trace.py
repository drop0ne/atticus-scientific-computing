"""Diagnostic-only trace of R40 Gaussian marginal 0, in a separate verifier process."""
import argparse
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import struct
import subprocess
import sys


R40 = "883ea16517d04dc79c773da7b60c37c437d326c6"
PRODUCER = "19aee8d3bac46e9794591beb63f9e2b8880243f3"
FIXTURE = "trials/elliptical_conditioning_v1.json"
PRIMARY = "tools/verify_elliptical_conditioning.py"
CAPTURES = "evidence/reusable_components_001"
ERROR_TARGET = Fraction(1, 10**80)


def require(test, reason):
    if not test:
        raise ValueError(reason)


def binary(value):
    value = float(value)
    return {"repr": repr(value), "hex": value.hex(), "bits": struct.pack(">d", value).hex()}


def git(root, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(root), *args])


def identity(root, name):
    data = (root / name).read_bytes()
    blob = git(root, "rev-parse", "HEAD:" + name).decode().strip()
    require(git(root, "cat-file", "blob", blob) == data, "Checkout blob mismatch " + name)
    return {"path": name, "git_blob": blob, "sha256": hashlib.sha256(data).hexdigest()}


def decimal_text(fraction, rounding):
    with localcontext() as ctx:
        ctx.prec = 70
        ctx.rounding = rounding
        return str(Decimal(fraction.numerator) / Decimal(fraction.denominator))


def alternating_integral(x, erf):
    """Exact rational alternating enclosure for integral exp(-t²) or atan(x), x >= 0."""
    term = total = x
    n = 0
    while True:
        multiplier = -x*x*Fraction(2*n+1, 2*n+3)
        if erf:
            multiplier /= n+1
        term *= multiplier
        # For erf, terms beyond this index are then decreasing. For atan, x < 1.
        if abs(term) < ERROR_TARGET and (not erf or x*x < n+1):
            return min(total, total+term), max(total, total+term)
        total += term
        n += 1


def reference_erfc(argument):
    """Enclose erfc of the exact binary64 argument, independently of libm."""
    a, b = alternating_integral(Fraction(1, 5), False)
    c, d = alternating_integral(Fraction(1, 239), False)
    # Machin's pi = 16 atan(1/5) - 4 atan(1/239). Bound its square root by integer sqrt.
    scale = 10**82
    pi_lo, pi_hi = 16*a-4*d, 16*b-4*c
    def floor_sqrt_scaled(q):
        return math.isqrt(q.numerator * scale**2 // q.denominator)
    sqrt_lo = Fraction(floor_sqrt_scaled(pi_lo), scale)
    sqrt_hi = Fraction(floor_sqrt_scaled(pi_hi)+1, scale)
    x = Fraction.from_float(argument)
    lo, hi = alternating_integral(abs(x), True)
    erf_lo, erf_hi = 2*lo/sqrt_hi, 2*hi/sqrt_lo
    lo, hi = (1-erf_hi, 1-erf_lo) if x >= 0 else (1+erf_lo, 1+erf_hi)
    require(float(lo) == float(hi), "Enclosure crosses a binary64 rounding midpoint")
    return {"lower_decimal": decimal_text(lo, "ROUND_FLOOR"),
            "upper_decimal": decimal_text(hi, "ROUND_CEILING"),
            "correctly_rounded": binary(float(lo)),
            "method": "Exact rational alternating integrals for erf and Machin pi; integer sqrt enclosure"}


def steps(sample, mean, variance, index, n):
    centered = sample - mean
    sigma = math.sqrt(variance)
    z = centered / sigma
    root_two = math.sqrt(2)
    argument = -z / root_two
    erfc = math.erfc(argument)
    p = erfc/2
    left, right = index/n, (index+1)/n
    return {"sample": sample, "mean": mean, "variance": variance, "centered": centered,
            "sqrt_variance": sigma, "standardized": z, "negated_standardized": -z,
            "sqrt_two": root_two, "erfc_argument": argument, "erfc_return": erfc,
            "cdf": p, "empirical_left": left, "empirical_right": right,
            "signed_left": p-left, "signed_right": p-right,
            "absolute_left": abs(p-left), "absolute_right": abs(p-right)}


def observed_classification(verifier, sample, case, lower, spec, stage):
    """Forward unchanged calls in one diagnostic invocation of the selected _classify."""
    calls, cdfs = [], []
    original_math, original_cdf = verifier.math, verifier._cdf

    class MathWitness:
        def __getattr__(self, name):
            original = getattr(original_math, name)
            if name not in ("sqrt", "erfc"):
                return original

            def observed(value):
                result = original(value)
                calls.append((name, float(value), result))
                return result

            return observed

    def observe_cdf(value, df):
        start = len(calls)
        result = original_cdf(value, df)
        cdfs.append((value, result, calls[start:]))
        return result

    try:
        verifier.math = MathWitness()
        verifier._cdf = observe_cdf
        probabilities, _ = verifier._classify(sample, case, lower, spec)
    finally:
        verifier.math, verifier._cdf = original_math, original_cdf
    expected = [("sqrt", 2.0, stage["sqrt_two"]),
                ("erfc", stage["erfc_argument"], stage["erfc_return"])]
    z, p, kernel_calls = cdfs[0]
    require(calls[0] == ("sqrt", stage["variance"], stage["sqrt_variance"])
            and kernel_calls == expected and binary(z) == binary(stage["standardized"])
            and binary(p) == binary(probabilities[0]) == binary(stage["cdf"]),
            "Selected verifier call witness disagrees with the operation trace")
    return {"standard_deviation_call": {"input": binary(calls[0][1]), "return": binary(calls[0][2])},
            "cdf_argument": binary(z), "cdf_return": binary(p),
            "cdf_calls": [{"function": op, "input": binary(x), "return": binary(y)}
                          for op, x, y in kernel_calls]}


def c_library(argument):
    path = Path(__file__).with_name("r41_diag_environment.py")
    spec = importlib.util.spec_from_file_location("r41_diag_environment", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.libm_erfc(argument)


def collect(archive, selected, historical):
    selected_rev = git(selected, "rev-parse", "HEAD").decode().strip()
    require(git(archive, "rev-parse", "HEAD").decode().strip() == R40, "Expected accepted R40 archive")
    require((selected_rev == PRODUCER) == historical, "Unexpected source selection")
    sys.path.insert(0, str(selected))
    from tools import verify_elliptical_conditioning as verifier

    require(Path(verifier.__file__).resolve() == (selected/PRIMARY).resolve(), "Wrong verifier imported")
    primary = identity(selected, PRIMARY)
    fixture = identity(selected, FIXTURE)
    require(fixture["sha256"] == verifier.REGISTERED, "Unregistered marginal fixture")
    spec = verifier._spec()
    case = spec["cases"]["g3"]
    mean, variance = case["location"][0], case["scatter"][0][0]
    require(case["df"] is None and case["dimension"] == 3, "Expected the fixed Gaussian g3")
    factor = verifier.factor_scatter if historical else verifier._reference_lower
    lower = factor(case["scatter"])
    manifest = json.loads((archive / CAPTURES / "manifest.json").read_bytes())
    shards, rows, row_ids = {}, [], []
    for name, entry in sorted(spec["operations"].items(), key=lambda kv: kv[1]["shard_index"]):
        if entry["case"] != "g3":
            continue
        path = CAPTURES + "/" + name + ".json"
        bound = identity(archive, path)
        envelope = json.loads((archive / path).read_bytes())
        result = envelope["result"]
        require(envelope["source"]["revision"] == PRODUCER and
                manifest["captures"][name+".json"]["sha256"] == bound["sha256"], "Unbound input " + name)
        original = verifier._rows(result, name, spec)
        width = spec["stream"]["chunk_rows"]
        for j, row in enumerate(original):
            chunk_nr, position = divmod(j, width)
            chunk = result["chunks"][chunk_nr]
            require(chunk["first_draw"]+position == len(rows), "Shard order mismatch")
            row_ids.append({"shard": name, "shard_index": entry["shard_index"], "row": j,
                            "original_position": len(rows), "chunk": chunk_nr,
                            "row_in_chunk": position, "chunk_sha256": chunk["sha256"]})
            rows.append(row)
        shards[name] = {**bound, "result_sha256": envelope["result_sha256"]}
    n = len(rows)
    require(n == spec["family"]["sample_size"], "Incomplete Gaussian marginal")
    # _case_checks uses Python stable sort on the captured CDF values (not sample values).
    cdfs = [verifier._classify(row, case, lower, spec)[0][0] for row in rows]
    order = sorted(range(n), key=cdfs.__getitem__)
    gaps = []
    for rank, original_pos in enumerate(order):
        p = cdfs[original_pos]
        gaps.append(max(abs(p-rank/n), abs(p-(rank+1)/n)))
    largest = max(gaps)
    ties = [i for i, gap in enumerate(gaps) if gap == largest]
    actual = verifier._case_checks("g3", rows, spec)[0]
    require(actual["test"] == "dkw_0" and binary(actual["observed"]) == binary(largest),
            "Trace diverged from selected verifier's original statistic")
    selected_ranks = sorted({j for i in ties for j in range(max(0, i-1), min(n, i+2))})
    details = {}
    for rank in selected_ranks:
        pos = order[rank]
        row = rows[pos]
        stage = steps(row[0], mean, variance, rank, n)
        require(binary(stage["cdf"]) == binary(cdfs[pos]) and
                binary(max(stage["absolute_left"],stage["absolute_right"])) == binary(gaps[rank]),
                "Traced operations diverged from selected verifier")
        side = [label for label in ("left", "right") if stage["absolute_"+label] == gaps[rank]]
        detail = {**row_ids[pos], "sorted_index": rank, "sample_vector": list(map(binary, row)),
                  "maximizing_sides": side, "stages": {k: binary(v) for k,v in stage.items()}}
        if rank in ties:
            detail["selected_verifier_calls"] = observed_classification(verifier, row, case, lower, spec, stage)
            detail["erfc_reference"] = reference_erfc(stage["erfc_argument"])
            detail["direct_libm"] = c_library(stage["erfc_argument"])
        details[str(rank)] = detail
    order_hash = hashlib.sha256(b"".join(struct.pack(">I", p) for p in order)).hexdigest()
    return {"case": "g3", "coordinate": 0, "test": "dkw_0", "sample_size": n,
            "archive_revision": R40, "producer_revision": PRODUCER, "verifier_revision": selected_rev,
            "primary": primary, "fixture": fixture, "shards": shards,
            "rank_convention": "zero-based, stable ascending CDF in shard/row order",
            "sort_order_sha256_be_uint32_positions": order_hash,
            "adjacent_equal_sorted_cdfs": sum(cdfs[a]==cdfs[b] for a,b in zip(order,order[1:])),
            "maximizing_indices": ties, "on_tie": "first sorted index; left residual wins an inner tie",
            "observed": binary(largest), "bound": binary(actual["bound"]), "statistical_pass": actual["pass"],
            "winner": details[str(ties[0])], "maxima_and_neighbors": details}


def trace(archive, selected, historical):
    """Return a non-qualifying trace using the selected primary's own classification and check."""
    command = [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()),
               "--source", str(selected), "--archive", str(archive)]
    if historical:
        command.append("--historical")
    return json.loads(subprocess.check_output(command))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    print(json.dumps(collect(args.archive.resolve(), args.source.resolve(), args.historical),
                     allow_nan=False, sort_keys=True))
