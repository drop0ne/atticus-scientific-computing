"""Replay complete t2 shards using exact Philox words and a scalar analytic survival function."""
import argparse
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from asc.contracts import require
from asc.numerical_arrays import binding
from asc.registered_results import canonical, check_result_shape, checked_json, decode_result
from asc.statistical_arrays import unpack_statistical
from tools.verify_statistical_foundations import philox_block
from trials.unequal_copula_operations import STUDENT_T_FAMILY_OPERATIONS

FIXTURE = ROOT / "trials/student_t_copula_v1.json"
REGISTERED = "b2297599a47000d341a6c81cfadcbd1dd40ee9c99012d718941bac512ce7ea85"


def _word_state(n, low, high):
    blocks = (n + 3) // 4
    return {"bit_generator": "Philox", "state": {"counter": [blocks, 0, 0, 0], "key": [low, high]},
            "buffer": philox_block(blocks, low, high) if n else [0] * 4,
            "buffer_pos": (n - 1) % 4 + 1, "has_uint32": 0, "uinteger": 0}


def _scalar_pair(uvw, rho):
    u, v, w = uvw
    require(0 <= u < 1 and 0 <= v < 1 and 0 < w < 1, "Invalid source or shared scale")
    radius = math.sqrt(-2 * math.log1p(-u))
    angle = math.tau * v
    z0, z1 = radius * math.cos(angle), radius * math.sin(angle)
    scale = math.sqrt(-math.log1p(-w))
    a = z0 / scale
    b = (rho * z0 + math.sqrt((1 - rho) * (1 + rho)) * z1) / scale

    def small_tail(z):
        h = math.hypot(z, math.sqrt(2))
        return 1 / (h * (h + abs(z)))

    px, py = small_tail(a), small_tail(b)
    return (4 * (px if a < 0 else 1 - px) - 2,
            -math.log1p(-py) if b < 0 else -math.log(py))


def _cdfs(pair):
    return (pair[0] + 2) / 4, -math.expm1(-pair[1])


def _region(pair, guard):
    p, q = _cdfs(pair)
    require(all(abs(x - t) > guard for x in (p, q) for t in (.1, .5, .9)), "Ambiguous threshold")
    return (p <= .5 and q <= .5, p >= .9 and q >= .9, p <= .1 and q <= .1,
            p >= .9 and q <= .1, p <= .1 and q >= .9)


def _ordering(a, b):
    require(a[0] != b[0] and a[1] != b[1], "Unresolved disjoint tie")
    return a[0] < b[0], a[1] < b[1]


def _observed(values, guard):
    hits = [sum(column) for column in zip(*(_region(row, guard) for row in values), strict=True)]
    concordances = [_ordering(a, b) for a, b in zip(values[::2], values[1::2], strict=True)]
    return {"quadrant_count": hits[0], "tail_counts": dict(zip(("UU", "LL", "UL", "LU"), hits[1:], strict=True)),
            "concordant_count": sum(x == y for x, y in concordances)}


def _verified_rows(report, op, spec):
    check_result_shape(report, op)
    require(op in spec["operations"], "Unregistered Student-t operation")
    case, stream = spec["operations"][op], spec["stream"]
    expected = {"schema": "ASC-STUDENT-T-COPULA-RESULT-1", "fixture_sha256": REGISTERED,
                "scope": spec["scope"], "empirical_validation": spec["empirical_validation"],
                "production_enabled": False, "df": 2, **case, "stream": stream,
                "source_ids": ["U", "V", "W"], "variable_ids": ["X", "Y"], "restart_verified": True}
    for name, expected_value in expected.items():
        require(canonical(report[name]) == canonical(expected_value), "Student-t identity: " + name)
    require(len(canonical(report)) <= spec["max_compact_result_bytes"], "Student-t result byte ceiling")
    low, high = stream["root_seed"], case["key_high"]
    for name, n in (("initial", stream["initial_words"]), ("checkpoint", stream["checkpoint_words"]),
                    ("final", stream["final_words"]), ("restored_final", stream["final_words"])):
        require(report[name] == _word_state(n, low, high), "Philox state: " + name)
    words = (word for block in range(1, stream["final_words"] // 4 + 1)
             for word in philox_block(block, low, high))
    source, samples, reference = [], [], []
    guard, tol = spec["threshold_guard_probability"], spec["tolerances"]
    width = stream["chunk_rows"]
    for index, chunk in enumerate(report["chunks"]):
        require(chunk["first_draw"] == case["row_offset"] + index * width, "Global chunk offset")
        require(binding({k: v for k, v in chunk.items() if k != "sha256"}) == chunk["sha256"],
                "Chunk byte identity")
        source_shape, raw = unpack_statistical(chunk["source_uniforms"], ["draw", "variable"])
        sample_shape, xy = unpack_statistical(chunk["marginals"], ["draw", "variable"])
        require(source_shape == [width, 3] and sample_shape == [width, 2], "Student-t chunk shape")
        for i in range(width):
            uvw = raw[3 * i:3 * i + 3]
            require(uvw == [math.ldexp(next(words) >> 11, -53) for _ in range(3)], "Philox word replay")
            target = _scalar_pair(uvw, case["rho"])
            pair = xy[2 * i:2 * i + 2]
            require(-2 <= pair[0] <= 2 and pair[1] >= 0, "Student-t marginal support")
            require(all(math.isclose(a, b, abs_tol=tol["transformed_absolute"], rel_tol=tol["transformed_relative"])
                        for a, b in zip(pair, target, strict=True)), "Student-t transform")
            require(_region(pair, guard) == _region(target, guard), "Threshold classification mismatch")
            source.append(uvw)
            samples.append(pair)
            reference.append(target)
    require(next(words, None) is None, "Incomplete Student-t stream")
    for i in range(0, len(samples), 2):
        require(_ordering(samples[i], samples[i + 1]) == _ordering(reference[i], reference[i + 1]),
                "Disjoint-pair reference order")
    split = stream["restart_after_rows"]
    require(report["restart_suffix_sha256"] == report["restored_suffix_sha256"]
            == binding([source[split:], samples[split:]]), "Original/restored suffix binding")
    require(_observed(samples, guard) == report["observed"], "Student-t count replay")
    return samples


def verify(report, operation=None):
    """Check one shard independently. This establishes stream identity and per-row math only."""
    spec = checked_json(FIXTURE, 5718, REGISTERED)
    require(type(report) is dict, "Expected Student-t result")
    op = report.get("operation") if operation is None else operation
    rows = _verified_rows(report, op, spec)
    return {"status": "PASS", "operation": op, "sample_pairs": len(rows),
            "result_bytes": len(canonical(report)), **report["observed"]}


def _dkw(p):
    n = len(p)
    return max(max(abs(v - i / n), abs(v - (i + 1) / n)) for i, v in enumerate(sorted(p)))


def _evaluate_family(grouped, spec):
    summaries, checks = [], []
    guard = spec["threshold_guard_probability"]
    bound = spec["comparison_budget"]["marginal_dkw_bound"]
    for case, samples in zip(spec["reference_cases"], grouped, strict=True):
        require(len(samples) == 2304, "Incorrect case size")
        observed = _observed(samples, guard)
        uniform, exponential = zip(*(_cdfs(xy) for xy in samples), strict=True)
        gaps = [_dkw(uniform), _dkw(exponential)]
        for name, gap in zip(("DKW_X", "DKW_Y"), gaps, strict=True):
            checks.append({"rho": case["rho"], "test": name, "observed": gap, "bound": bound, "pass": gap <= bound})
        counts = {"quadrant": observed["quadrant_count"], "disjoint_concordance": observed["concordant_count"],
                  **observed["tail_counts"]}
        for test, (lo, hi) in case["accept_counts"].items():
            checks.append({"rho": case["rho"], "test": test, "observed": counts[test],
                           "bounds": [lo, hi], "pass": lo <= counts[test] <= hi})
        summaries.append({"rho": case["rho"], "sample_pairs": len(samples), "dkw": gaps, "counts": observed,
                          "finite_same_tail_conditional_reference": case["same_tail_conditional_at_q"],
                          "asymptotic_same_tail_lambda_reference": case["same_tail_asymptotic_lambda"]})
    tails = summaries[1]["counts"]["tail_counts"]
    total = tails["UU"] + tails["LL"]
    minimum = spec["rho0_counterfactual"]["reject_gaussian_when_UU_plus_LL_ge"]
    checks.append({"rho": 0, "test": "reject_gaussian_independence_counterfactual", "observed": total,
                   "minimum": minimum, "pass": total >= minimum})
    require(len(checks) == spec["comparison_budget"]["comparisons"], "Incomplete statistical family")
    return {"status": "PASS" if all(c["pass"] for c in checks) else "FAIL_OR_INCONCLUSIVE",
            "family_alpha": spec["comparison_budget"]["family_alpha"], "comparisons": len(checks),
            "sample_pairs": sum(map(len, grouped)), "checks": checks, "cases": summaries,
            "scatter_semantics": spec["correlation_semantics"], "latent_variance": "INFINITE",
            "scope": spec["scope"], "empirical_validation": "NOT_APPLICABLE"}


def verify_study(results):
    """Verify 18 actual shards in mathematical case order before testing 6,912 paired samples."""
    spec = checked_json(FIXTURE, 5718, REGISTERED)
    require(type(results) is dict and tuple(results) == tuple(STUDENT_T_FAMILY_OPERATIONS)
            and set(results) == spec["operations"].keys(), "Incomplete or unordered Student-t family")
    grouped = [[], [], []]
    for op, report in results.items():
        case = spec["operations"][op]
        require(case["row_offset"] == len(grouped[case["case_index"]]), "Noncontiguous family")
        grouped[case["case_index"]].extend(_verified_rows(report, op, spec))
    return _evaluate_family(grouped, spec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    args = parser.parse_args()
    with args.payload.open("rb") as file:
        report = decode_result(file.read(60001), 60000)
    print(canonical(verify(report)).decode("ascii"))
