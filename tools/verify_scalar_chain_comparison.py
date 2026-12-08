"""Offline mathematical, resource-observation and launch-count replay of the scalar comparison."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc import dev_scalar_chain as chain
from asc.contracts import unique_object
from tools import research_reuse_cases as cases, verify_research_reuse as prior
from tools.run_scalar_chain_comparison import CHAIN_SOURCES, SOURCES, operands, summarize


def _single(sample, case, index, kernel, sources, seen):
    prior._shape(sample, "case request receipt receipt_sha256 verified timing_ns", "single-worker sample fields")
    wire = chain.make_request(operands(case), request_id=f"comparison-{case}-{index}")
    prior._need(sample["case"] == case and sample["request"] == wire.decode("ascii"), "expected exact outer fixture bytes")
    req = chain.decode(wire)
    r = sample["receipt"]
    prior._shape(r, "schema_version scope kind probe request_id request_sha256 worker_request_sha256 capability_id "
                 "capability_revision limits usage controls identity output observations checks status code worker_phases_ns", "trial fields")
    digest = prior._sha(prior._canonical(r))
    prior._need(digest == sample["receipt_sha256"] and digest not in seen, "duplicate or unbound trial receipt")
    seen.add(digest)
    prior._need(r["scope"] == "TRUSTED_DEVELOPMENT" and r["kind"] == "SCALAR_CHAIN_TRIAL" and r["probe"] is None
                and r["schema_version"] == "ASC-DEV-WORKER-1" and r["capability_id"] == chain.CAPABILITY
                and r["capability_revision"] == "1" and r["request_id"] == req["request_id"]
                and r["worker_request_sha256"] == r["request_sha256"] == prior._sha(wire), "outer worker scope/binding")
    t = sample["timing_ns"]
    prior._timing(t, "build execute verify independent_verify end_to_end")
    prior._need(t["build"] + t["execute"] + t["verify"] + t["independent_verify"] == t["end_to_end"], "inconsistent whole-plan timings")
    prior._worker_measurements(r, req, t["execute"], kernel, sources)
    phases = r["worker_phases_ns"]
    prior._timing(phases, "launch_to_verified_ready ready_to_exchange_end reap_and_close")
    prior._need(all(t > 0 for t in phases.values()) and sum(phases.values()) == r["usage"]["wall_ns"]
                and phases["launch_to_verified_ready"] + phases["ready_to_exchange_end"] <= r["limits"]["wall_time_ms"] * 1000000,
                "inconsistent worker phases or execution exceeded ceiling")
    prior._need(r["usage"]["peak_rss_bytes"] <= r["limits"]["memory_bytes"], "excessive peak RSS")
    prior._need(sample["verified"] is True and chain.verify_chain(wire, r["output"], r["code"], r["observations"]),
                "intermediate checks or their exact request bindings failed")
    checks = dict.fromkeys(prior.DIMENSIONS, "NOT_RUN")
    if case == "scalar_chain":
        prior._need(r["status"] == "SUCCESS" and r["code"] is None and r["output"] == cases.reference(case)
                    and cases.verify_workflow(case, r["output"]), "independent fixed-chain answer")
        checks = dict.fromkeys(prior.DIMENSIONS, "NOT_APPLICABLE")
        checks["mathematical"] = "PASS"
    else:
        expected, count = {"zero_divisor": ("INVALID_OPERATION", 4),
                           "intermediate_overflow": ("OUTPUT_LIMIT_EXCEEDED", 2)}[case]
        prior._need(r["status"] == "ERROR" and r["code"] == expected and r["output"] is None
                    and len(r["observations"]["steps"]) == count, "specific domain/boundary refusal")
    prior._equal(r["checks"], checks, "mathematical and nonapplicable checks")


def verify(report, *, expected_revision=None, require_clean=False):
    result = {"status": "FAIL", "errors": [], "execution_authenticity": "UNKNOWN"}
    try:
        prior._shape(report, "schema revision clean_sources source_sha256 runtime system machine kernel distribution "
                     "samples controls comparison execution_authenticity holds units", "report fields")
        prior._need(report["schema"] == "ASC-SCALAR-CHAIN-COMPARISON-1" and report["runtime"] == "3.14.10"
                    and report["system"] == "Linux" and report["machine"] == "x86_64" and report["units"] == "dimensionless"
                    and report["execution_authenticity"] == "UNKNOWN" and type(report["clean_sources"]) is bool
                    and re.fullmatch(r"[0-9a-f]{40}", report["revision"])
                    and (expected_revision is None or report["revision"] == expected_revision)
                    and (not require_clean or report["clean_sources"]), "revision, host, or scope")
        prior._shape(report["distribution"], "id version", "distribution identity")
        prior._need(all(isinstance(v, str) and v for v in report["distribution"].values()), "distribution observation")
        prior._equal(report["holds"], prior.HOLDS, "acceptance holds")
        prior._equal(report["source_sha256"], prior._source_hashes(SOURCES), "measurement and replay source identities")
        kernel, seen, pids = report["kernel"], set(), set()
        local_sources = prior._source_hashes(prior.WORKER_SOURCES)
        chain_sources = prior._source_hashes(CHAIN_SOURCES)
        records = report["samples"]
        prior._need(type(records) is list and 1 <= len(records) <= 5, "comparison repetition bound")
        def distinct(r):
            pid = r["usage"]["worker_pid"]
            prior._need(pid not in pids, "comparison cannot distinguish reused worker PID")
            pids.add(pid)
        for index, pair in enumerate(records, 1):
            prior._shape(pair, "repeat sequential single_worker", "paired sample fields")
            seq, candidate = pair["sequential"], pair["single_worker"]
            prior._need(prior._integer(pair["repeat"], index, index) and prior._integer(seq["repeat"], index, index)
                        and seq["workflow"] == "scalar_chain", "wrong comparison sample")
            prior._replay_sample(seq, cases, kernel, local_sources, seen)
            _single(candidate, "scalar_chain", index, kernel, chain_sources, seen)
            prior._need(len(seq["steps"]) == 4, "expected four separate supervised scalar calls")
            for a, b in zip(seq["steps"], candidate["receipt"]["observations"]["steps"], strict=True):
                prior._equal(a["receipt"]["output"], b["output"], "independent comparison of step results")
                distinct(a["receipt"])
            distinct(candidate["receipt"])
        controls = report["controls"]
        prior._need(type(controls) is list and len(controls) == 2, "expected negative cases")
        for sample, case in zip(controls, ("zero_divisor", "intermediate_overflow"), strict=True):
            _single(sample, case, 0, kernel, chain_sources, seen)
            distinct(sample["receipt"])
        prior._equal(report["comparison"], summarize(records), "observed launches and median costs")
        result["status"] = "PASS"
    except (KeyError, IndexError, OSError, TypeError, ValueError, OverflowError, RecursionError) as exc:
        result["errors"].append(str(exc)[:256])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--expected-revision")
    parser.add_argument("--require-clean", action="store_true")
    args = parser.parse_args()
    with args.report.open("rb") as stream:
        data = stream.read(prior.REPORT_LIMIT + 1)
    if len(data) > prior.REPORT_LIMIT:
        parser.error("report exceeds bounded replay size")
    result = verify(json.loads(data, object_pairs_hook=unique_object), expected_revision=args.expected_revision,
                    require_clean=args.require_clean)
    print(json.dumps(result, sort_keys=True))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
