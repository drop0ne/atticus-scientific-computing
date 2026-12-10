"""Measure the registered one-coordinate conditioning calls in fresh Linux processes."""
import argparse
from collections import Counter
from fractions import Fraction
import fractions
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import sysconfig
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc import elliptical
from tools import conditioning_r41a_reference as oracle
from tools.conditioning_r41a_registration import check_case
from tools.run_conditioning_r41a import observe, source_identity

REGISTER = "trials/r41a03_resource_registration.json"
PROOF = "docs/R41A03_ARITHMETIC_BOUNDS.md"
SCRIPT = "tools/measure_r41a03_conditioning.py"
OPERATIONS = ("_add", "_sub", "_mul", "_div", "__pow__")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def registration():
    return json.loads((ROOT / REGISTER).read_bytes())


def decode_constants(value, constants):
    if isinstance(value, list):
        return [decode_constants(x, constants) for x in value]
    if isinstance(value, str):
        return float.fromhex(constants.get(value, value))
    return value


def cases_in(reg):
    original = oracle.load_cases()
    require(len(original) == reg["parent_case_count"], "parent fixture count")
    by_id = {case["id"]: case for case in original}
    for item in reg["additional_cases"]:
        case = {k: v for k, v in item.items() if k != "status"}
        for k in ("location", "scatter", "observed_value"):
            case[k] = decode_constants(case[k], reg["constant_encoding"])
        ref = oracle.expected(case)
        require(ref["status"] == item["status"], "extreme oracle disposition: " + case["id"])
        require(case["id"] not in by_id, "duplicate case")
        by_id[case["id"]] = dict(case, expected=ref)
    ids = [i for group in reg["groups"].values() for i in group]
    require(Counter(ids) == Counter(by_id.keys()), "case partition differs")
    return by_id


class ArithmeticTrace:
    """Observe Python arithmetic locals and returns; never replace a numerical function."""

    def __init__(self):
        self.fraction_filename = Fraction._add.__code__.co_filename
        self.files = {
            elliptical.condition.__code__.co_filename: "asc.elliptical",
            self.fraction_filename: "fractions",
        }
        self.maxima = {k: {"bits": 0, "site": None} for k in
                       ("numerator", "denominator", "integer")}
        self.operations = Counter()
        self.fraction_returns = 0

    def sample(self, kind, bits, frame):
        if bits > self.maxima[kind]["bits"]:
            site = self.files[frame.f_code.co_filename] + "." + frame.f_code.co_name
            self.maxima[kind] = {"bits": bits, "site": site, "line": frame.f_lineno}

    def value(self, item, frame):
        if isinstance(item, Fraction):
            # Constructor frames can expose the instance before both slots are set.
            numerator = getattr(item, "numerator", None)
            denominator = getattr(item, "denominator", None)
            if numerator is not None and denominator is not None:
                self.sample("numerator", numerator.bit_length(), frame)
                self.sample("denominator", denominator.bit_length(), frame)
        elif type(item) is int:
            self.sample("integer", item.bit_length(), frame)

    def trace(self, frame, event, value):
        filename = frame.f_code.co_filename
        if filename not in self.files:
            return None
        if event in ("line", "return"):
            for item in frame.f_locals.values():
                self.value(item, frame)
        if event == "return":
            self.value(value, frame)
            if filename == self.fraction_filename and isinstance(value, Fraction):
                self.fraction_returns += 1
                if frame.f_code.co_name in OPERATIONS:
                    self.operations[frame.f_code.co_name] += 1
        return self.trace

    def summary(self, gates):
        require(self.fraction_returns > 0 and self.operations, "missing arithmetic observations")
        for kind, limit in (("numerator", "max_reduced_numerator_bits"),
                            ("denominator", "max_reduced_denominator_bits"),
                            ("integer", "max_visible_integer_bits")):
            require(0 < self.maxima[kind]["bits"] <= gates[limit], kind + " bit envelope")
        return {"peak_bits": self.maxima, "fraction_return_events": self.fraction_returns,
                "fraction_operation_return_counts": dict(self.operations)}


def child(group, mode, reg):
    import resource  # Linux ru_maxrss is in KiB.

    def rss_bytes():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024

    cases = cases_in(reg)
    gates = reg["gates"]
    repeats = gates["clean_repeats_per_case"] if mode == "clean" else gates["traced_repeats_per_case"]
    tracer = ArithmeticTrace() if mode == "trace" else None
    receipt = {"group": group, "mode": mode, "pid": os.getpid(),
               "repeats_per_case": repeats, "case_results": []}
    baseline = rss_bytes()
    for case_id in reg["groups"][group]:
        case = cases[case_id]
        observations = []
        for _ in range(repeats):
            if tracer:
                sys.settrace(tracer.trace)
            try:
                wall = time.perf_counter_ns()
                cpu = time.process_time_ns()
                outputs, _parent = observe(case)
                cpu_ns = time.process_time_ns() - cpu
                wall_ns = time.perf_counter_ns() - wall
            finally:
                if tracer:
                    sys.settrace(None)
            check_case(case, outputs)
            if mode == "clean":
                observations.append({"wall_ns": wall_ns, "process_cpu_ns": cpu_ns})
        row = {"id": case_id, "expected": case["expected"]["status"],
               "verified_apis": list(outputs)}
        if mode == "clean":
            row["samples"] = observations
        receipt["case_results"].append(row)
    if tracer:
        receipt["arithmetic"] = tracer.summary(gates)
    else:
        receipt["baseline_high_water_rss_bytes"] = baseline
        receipt["process_high_water_rss_bytes"] = rss_bytes()
        require(receipt["process_high_water_rss_bytes"] >= baseline > 0, "missing process RSS")
    receipt["status"] = "PASS"
    return receipt


def identity():
    source = source_identity()
    for path in (REGISTER, PROOF, SCRIPT, ".python-version"):
        raw = (ROOT / path).read_bytes()
        oid = subprocess.check_output(["git", "rev-parse", source["revision"] + ":" + path],
                                      cwd=ROOT, text=True).strip()
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        require(blob == oid, "working source differs: " + path)
        source["files"][path] = {"git_blob": oid, "sha256": hashlib.sha256(raw).hexdigest()}
    return source


def qualify(reg):
    source = identity()
    python = platform.python_version()
    require(platform.system() == "Linux" and sys.implementation.name == "cpython" and
            python == (ROOT / ".python-version").read_text().strip() and
            sysconfig.get_config_var("Py_GIL_DISABLED") in (None, 0, "0", "")
            and sys.float_info.mant_dig == 53
            and sys.float_info.max_exp == 1024 and math.ulp(0.) == 2.0**-1074,
            "requires the pinned standard-GIL CPython on binary64 Linux")
    rows = []
    for group in reg["groups"]:
        for mode in ("clean", "trace"):
            cmd = [sys.executable, "-I", "-B", str(ROOT / SCRIPT), "--child", group, mode]
            try:
                proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                      timeout=reg["gates"]["timeout_seconds_per_child"])
                row = json.loads(proc.stdout)
                require(isinstance(row, dict) and row.get("group") == group
                        and row.get("mode") == mode, "child identity")
                require((row["status"] == "PASS") == (proc.returncode == 0), "child exit status")
                rows.append(row)
            except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                rows.append({"group": group, "mode": mode, "status": "FAIL", "error": str(exc)})
    counts = Counter()
    for row in rows:
        if row["mode"] == "trace" and row["status"] == "PASS":
            counts.update(row["arithmetic"]["fraction_operation_return_counts"])
    ok = (all(row["status"] == "PASS" for row in rows)
          and all(counts[op] > 0 for op in OPERATIONS) and identity() == source)
    return {"schema": "ASC-R41A03-CONDITIONING-RESOURCES-1", "status": "PASS" if ok else "FAIL",
            "source": source, "python": python, "system": platform.system(),
            "machine": platform.machine(), "kernel": platform.release(),
            "fractions_sha256": hashlib.sha256(Path(fractions.__file__).read_bytes()).hexdigest(),
            "registered_limits": reg["gates"], "children": rows,
            "fraction_operation_return_counts": dict(counts)}


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("output", type=Path, nargs="?")
    cli.add_argument("--child", nargs=2, metavar=("GROUP", "MODE"))
    args = cli.parse_args()
    reg = registration()
    if args.child:
        group, mode = args.child
        if args.output or group not in reg["groups"] or mode not in ("clean", "trace"):
            cli.error("unregistered child invocation")
        try:
            result = child(group, mode, reg)
        except Exception as exc:
            result = {"status": "FAIL", "group": group, "mode": mode,
                      "exception": type(exc).__name__, "error": str(exc)}
        print(json.dumps(result, allow_nan=False))
    else:
        if not args.output or args.output.exists():
            cli.error("supply a fresh output file for this attempt")
        result = qualify(reg)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2, allow_nan=False)
            stream.write("\n")
        print(result["status"], args.output)
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    sys.exit(main())
