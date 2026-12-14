"""Isolated local R42 qualification. See docs/R42_A02.md for trust requirements."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PIN = "0006611b2ff7facb16b72ecff09ec5afc24f5fe6b8e5145f0281360a86676267"
REGISTER_PIN = "95377dfc10ec7597cca4ab0855fdedab45c82a6ee8ee2f0294c41a02d1fa8374"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned(path, expected):
    raw = path.read_bytes()
    check(sha(raw) == expected, "EXTERNAL_PIN " + path.name)
    return json.loads(raw)


def freeze(path, record):
    data = encode(record)
    with path.open("xb") as handle:
        handle.write(data)
    check(path.read_bytes() == data, "READBACK")


def observe(plan, phase, instance, directory, pin):
    from tools.r41_reference_identity import verify_runtime
    source = plan["source"]
    runtime = verify_runtime(instance)
    check(runtime["fingerprint_sha256"] == source["runtime_fingerprint"] == RUNTIME_PIN,
          "RUNTIME_BINDING")
    check(source["role"] == "CAPTURED" and plan["scope"] == "WORKER_CANDIDATE", "ROLE")
    expected = plan["invocations"][phase]
    check(expected == [v if v != pin else "$DETACHED_PIN" for v in sys.orig_argv[1:]]
          and str(ROOT) == plan["checkout"] and Path.cwd() == ROOT, "INVOCATION")
    check(plan["closure"]["research/r42_a01/registration.json"] == REGISTER_PIN, "A01")
    check(sha(encode(plan["closure"])) == source["closure_sha256"], "CLOSURE_PIN")
    git = subprocess.check_output(["git", "show", "-s", "--format=%H %T", "HEAD"],
                                  cwd=ROOT, text=True).strip().split()
    check(git == [source["revision"], source["tree"]], "GIT_IDENTITY")
    for name, expected_sha in plan["closure"].items():
        path = ROOT / name
        check(path.resolve() == path and sha(path.read_bytes()) == expected_sha, "SOURCE " + name)
    modules = {}
    stdlib = (instance / "python/lib/python3.14").resolve()
    for name, module in list(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if not filename:
            continue
        path = Path(filename).resolve()
        if path.is_relative_to(stdlib):
            modules[name] = "stdlib/" + str(path.relative_to(stdlib))
        else:
            check(path.is_relative_to(ROOT), "EXTERNAL_IMPORT " + name)
            rel = str(path.relative_to(ROOT))
            check(rel in plan["closure"], "UNREGISTERED_IMPORT " + rel)
            modules[name] = rel
    pinned(directory / "anchors.json", plan["anchors_sha256"])
    pinned(directory / "plan.json", pin)
    return {"runtime": runtime, "imports": modules, "git": git, "source": source,
            "phase": phase, "pin": pin, "attempt": plan["attempt"]}


def reject(call, expected):
    try:
        call()
    except ValueError as error:
        check(str(error) == expected, "WRONG_GUARD " + str(error))
        return {"expected": expected, "observed": str(error)}
    raise ValueError("ACCEPTED_INVALID " + expected)


def round_trip(phase, work, detached, source):
    from asc.conditional_provenance import extend
    from asc.conditional_wire import real
    from tools.r42_checkpoint import publish, restore

    def load(stem, i):
        file = work / "captures" / (stem + "-" + str(i))
        return file.with_suffix(".json").read_bytes(), json.loads(file.with_suffix(".v1.json").read_bytes())

    results = {}
    for family in ("G-DYADIC", "T-DYADIC"):
        for order in ("YZ", "ZY"):
            name = family + "/XYZ/" + order
            stem = name.replace("/", "-")
            location = work / "checkpoints" / stem
            anchors = detached["paths"][name]["prefixes"]
            h1, h2 = (a["sidecar_sha256"] for a in anchors)
            prefix, terminal = load(stem, 1), load(stem, 2)
            other = load(stem[:-2] + order[::-1], 2)
            info = results[name] = {"case_id": "S01", "anchors": anchors, "phase": phase}
            if phase == "capture":
                info["first"] = publish(location, *prefix, anchors, source, None)
                check(info["first"] == "COMMITTED", "PREFIX_COMMIT")
            elif phase == "extend":
                restored = restore(location, anchors, source, h1)
                check(restored[0] == prefix[0] and encode(restored[1]) == encode(prefix[1]), "PREFIX")
                last = anchors[1]["observations"][-1]
                request = (last["coordinate"], real(last["value"]))
                before = (location / "step-1.json").read_bytes()
                info["conflicting_prefix"] = reject(
                    lambda: publish(location, *other, anchors, source, h1), "CONFLICT")
                info["invalid_binding"] = reject(
                    lambda: extend(*restored, anchors[0], dict(anchors[1], sidecar_sha256="0"*64),
                                   source, request), "SIDECAR_DIGEST")
                info["wrong_schedule"] = reject(
                    lambda: extend(*restored, *anchors, source, (request[0], -request[1])), "SCHEDULE")
                check(before == (location / "step-1.json").read_bytes()
                      and not (location / "step-2.json").exists(), "FAILED_EXTENSION_WROTE_DATA")
                child = extend(*restore(location, anchors, source, h1), *anchors, source, request)
                check(child[0] == terminal[0] and encode(child[1]) == encode(terminal[1]), "CONTINUATION")
                info["second"] = publish(location, *child, anchors, source, h1)
                check(info["second"] == "COMMITTED", "SECOND_COMMIT")
            else:
                restored = restore(location, anchors, source, h2)
                check(restored[0] == terminal[0] and encode(restored[1]) == encode(terminal[1]),
                      "FINAL_RESTORE")
                info["retry"] = publish(location, *terminal, anchors, source, h2)
                check(info["retry"] == "IDENTICAL_RETRY", "RETRY")
                info["conflict"] = reject(lambda: publish(location, *other, anchors, source, h2), "CONFLICT")
                info["rollback"] = reject(lambda: publish(location, *prefix, anchors, source, h2), "ROLLBACK")
                info["stale_receipt"] = reject(lambda: restore(location, anchors, source, h1), "ROLLBACK")
                with tempfile.TemporaryDirectory() as scratch:
                    copy = Path(scratch)
                    (copy / "step-1.json").write_bytes((location / "step-1.json").read_bytes())
                    info["deleted_head"] = reject(lambda: restore(copy, anchors, source, h2), "ROLLBACK")
                    bad = json.loads((location / "step-2.json").read_bytes())
                    (copy / "step-2.json").write_bytes(encode(dict(bad, receipt=anchors[0])))
                    info["swapped_receipt"] = reject(
                        lambda: restore(copy, anchors, source, h2), "RECEIPT_SUBSTITUTION")
                check(restore(location, anchors, source, h2)[0] == terminal[0], "HEAD_CHANGED")
            info["disposition"] = "PASS"
    return results


def main():
    start, cpu = time.perf_counter_ns(), time.process_time_ns()
    phase, instance, directory, pin = sys.argv[1:]
    check(phase in ("capture", "extend", "restore", "integrity"), "PHASE")
    instance, directory = Path(instance).resolve(), Path(directory).resolve()
    plan = pinned(directory / "plan.json", pin)
    anchors = pinned(directory / "anchors.json", plan["anchors_sha256"])
    source = plan["source"]
    check(source == anchors["source"], "SOURCE_BINDING")
    work = directory / "results"
    work.mkdir(exist_ok=True)
    sys.path.insert(0, str(ROOT))
    before = observe(plan, phase, instance, directory, pin)
    freeze(work / (phase + ".before.json"), before)
    result = {"status": "FAIL", "phase": phase, "attempt": plan["attempt"], "pin": pin}
    try:
        if phase == "capture":
            from tools.qualify_r42_math import run
            matrix = run(source, anchors, work / "captures")
            freeze(work / "matrix.json", matrix)
            check(matrix["status"] == "PASS", "MATRIX")
        if phase == "integrity":
            from tools.qualify_r42_integrity import run
            evidence = run()
            freeze(work / "integrity.json", evidence)
            check(evidence["status"] == "PASS", "INTEGRITY")
        else:
            result["restoration"] = round_trip(phase, work, anchors, source)
        if phase == "restore":
            from tools.r42_interruptions import run as interrupt
            trials = interrupt(work, anchors, source)
            freeze(work / "interruptions.json", trials)
            check(trials["status"] == "PASS", "INTERRUPTIONS")
        if phase == "integrity":
            from tools.r42_zero import run as signs
            zeros = signs()
            freeze(work / "signed-zero.json", zeros)
            check(zeros["status"] == "PASS", "SIGNED_ZERO")
        result["status"] = "PASS"
    finally:
        after = observe(plan, phase, instance, directory, pin)
        freeze(work / (phase + ".after.json"), after)
        check(before["runtime"]["observed"]["required"] == after["runtime"]["observed"]["required"],
              "RUNTIME_DRIFT")
        result["elapsed_ns"] = time.perf_counter_ns() - start
        result["cpu_ns"] = time.process_time_ns() - cpu
        result["peak_rss_kib"] = int(next(line for line in Path("/proc/self/status").read_text().splitlines()
                                           if line.startswith("VmHWM:")).split()[1])
        freeze(work / (phase + ".summary.json"), result)
    print(phase, result["status"], pin)


if __name__ == "__main__":
    main()
