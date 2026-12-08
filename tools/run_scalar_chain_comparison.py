"""Compare the fixed exact scalar chain in one confined worker and four supervised client calls."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc import dev_scalar_chain as chain, local
from tools import research_reuse_cases as cases, run_research_reuse as sequential
from tools import verify_research_reuse as prior


SOURCES = tuple(sorted(set(prior.WORKER_SOURCES + prior.REPORT_SOURCES + (
    "asc/dev_scalar_chain.py", "tools/run_scalar_chain_comparison.py", "tools/verify_scalar_chain_comparison.py"))))
CHAIN_SOURCES = (".python-version", "asc/__init__.py", "asc/contracts.py", "asc/dev_arithmetic.py",
                 "asc/dev_scalar_chain.py", "asc/dev_worker.py", "asc/dev_worker_child.py", "asc/evidence.py",
                 "asc/registry.py", "asc/resources.py", "state/resource_policy.json")


def operands(case):
    def integer(n):
        return {"type": "integer", "value": str(n)}
    def rational(p, q):
        return {"type": "rational", "numerator": str(p), "denominator": str(q)}
    arguments = dict(left=integer(-84), right=integer(30), multiplier=rational(-7, 15),
                     addend=rational(11, 6), divisor=rational(-29, 14))
    if case == "zero_divisor":
        arguments["divisor"] = integer(0)
    elif case == "intermediate_overflow":
        arguments["multiplier"] = integer("9" * 128)
    elif case != "scalar_chain":
        raise ValueError("unknown comparison fixture")
    return arguments


def fused(case, index):
    start = perf_counter_ns()
    wire = chain.make_request(operands(case), request_id=f"comparison-{case}-{index}")
    built = perf_counter_ns()
    row = chain.execute(wire)
    executed = perf_counter_ns()
    # Retain unavailable and failed native rows for diagnosis.
    try:
        verified = chain.verify_chain(wire, row["output"], row["code"], row["observations"])
    except (TypeError, KeyError, ValueError):
        verified = False
    replayed = perf_counter_ns()
    if case == "scalar_chain":
        verified = verified and cases.verify_workflow(case, row["output"]) and row["output"] == cases.expected(case)
    ended = perf_counter_ns()
    return {"case": case, "request": wire.decode("ascii"), "receipt": row,
            "receipt_sha256": prior._sha(prior._canonical(row)), "verified": verified,
            "timing_ns": {"build": built - start, "execute": executed - built, "verify": replayed - executed,
                          "independent_verify": ended - replayed, "end_to_end": ended - start}}


def summarize(samples):
    seq_wall, single_wall, seq_verify, single_verify = [], [], [], []
    seq_rss, single_rss, seq_pids, single_pids = [], [], [], []
    for sample in samples:
        seq, single = sample["sequential"], sample["single_worker"]
        seq_timer, single_timer = seq["timing_ns"], single["timing_ns"]
        seq_wall.append(seq_timer["workflow"] + seq_timer["independent_verify"])
        single_wall.append(single_timer["end_to_end"])
        seq_verify.append(sum(step["timing_ns"]["verify"] for step in seq["steps"]) + seq_timer["independent_verify"])
        single_verify.append(single_timer["verify"] + single_timer["independent_verify"])
        usages = [step["receipt"]["usage"] for step in seq["steps"]]
        seq_rss.append(max((usage["peak_rss_bytes"] or 0 for usage in usages), default=0))
        single_rss.append(single["receipt"]["usage"]["peak_rss_bytes"] or 0)
        seq_pids.extend(usage["worker_pid"] for usage in usages)
        single_pids.append(single["receipt"]["usage"]["worker_pid"])
    return {"sequential_worker_launches": sum(pid is not None for pid in seq_pids),
            "single_worker_launches": sum(pid is not None for pid in single_pids),
            "sequential_median_ns": median(seq_wall), "single_worker_median_ns": median(single_wall),
            "sequential_verification_median_ns": median(seq_verify), "single_worker_verification_median_ns": median(single_verify),
            "sequential_highest_child_rss_median_bytes": median(seq_rss), "single_worker_peak_rss_median_bytes": median(single_rss)}


def run(repeats):
    if not prior._integer(repeats, 1, 5):
        raise ValueError("comparison uses one to five paired repetitions")
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()
    revision = git("rev-parse", "HEAD")
    clean = not git("status", "--porcelain", "--", *SOURCES)
    records = []
    for index in range(1, repeats + 1):
        # Alternate first execution to reduce consistent warm-cache order bias.
        if index % 2:
            seq = sequential.sample(local, cases, "scalar_chain", index)
            combined = fused("scalar_chain", index)
        else:
            combined = fused("scalar_chain", index)
            seq = sequential.sample(local, cases, "scalar_chain", index)
        records.append({"repeat": index, "sequential": seq, "single_worker": combined})
    distro = platform.freedesktop_os_release()
    return {"schema": "ASC-SCALAR-CHAIN-COMPARISON-1", "revision": revision, "clean_sources": clean,
            "source_sha256": prior._source_hashes(SOURCES), "runtime": platform.python_version(),
            "system": platform.system(), "machine": platform.machine(), "kernel": platform.release(),
            "distribution": {"id": distro.get("ID"), "version": distro.get("VERSION_ID")},
            "samples": records, "controls": [fused(name, 0) for name in ("zero_divisor", "intermediate_overflow")],
            "comparison": summarize(records), "execution_authenticity": "UNKNOWN",
            "holds": dict(prior.HOLDS), "units": "dimensionless"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", choices=range(1, 6), type=int, default=3)
    parser.add_argument("--output", required=True, type=Path, help="new file for complete raw receipts")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("choose a new output path")
    report = run(args.repeats)
    from tools.verify_scalar_chain_comparison import verify
    check = verify(report)
    data = prior._canonical(report) + b"\n"
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({"status": check["status"], "errors": check["errors"], "sha256": hashlib.sha256(data).hexdigest(),
                      **report["comparison"]}, sort_keys=True))
    return int(check["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
