"""Run four fixed developer examples and emit their reproducible observations."""
import hashlib
import json
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.dev_arithmetic import compute_trusted
from check_runtime import observed_runtime, verify_runtime
from validate_state import load


def integer(value):
    return {"type": "integer", "value": str(value)}


def rational(numerator, denominator):
    return {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}


# Expected values are hand-derived constants, independent of compute_trusted.
EXAMPLES = (
    ("math.rational.add", rational(1, 2), rational(-1, 3), rational(1, 6)),
    ("math.rational.multiply", rational(-3, 5), rational(10, 9), rational(-2, 3)),
    ("math.rational.divide", integer(4), rational(-6, 5), rational(-10, 3)),
    ("math.integer.gcd", integer(-84), integer(126), integer(42)),
)


def example_payload(capability, a, b, *, wall_time_ms=1000):
    """Encode a fixed-example request with the harness's wall-time budget."""
    request = {
        "schema_version": "0.1", "request_id": "example-" + capability.split(".")[-1],
        "capability_id": capability, "capability_revision": "1",
        "arguments": {"a": a, "b": b}, "precision": {"mode": "exact"},
        "assumptions": [], "limits": {"wall_time_ms": wall_time_ms, "memory_bytes": 134217728},
    }
    return json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8")


def main():
    """Emit one UTF-8 JSON report and fail if any analytic example disagrees."""
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/run_arithmetic_examples.py")
    runtime = observed_runtime()
    verify_runtime(runtime, load("runtime.json"))
    examples = []
    for capability, a, b, expected in EXAMPLES:
        payload = example_payload(capability, a, b)
        observed = compute_trusted(payload)
        examples.append({
            "capability_id": capability,
            "request_utf8": payload.decode("utf-8"),
            "request_sha256": hashlib.sha256(payload).hexdigest(),
            "expected": expected, "observed": observed,
            "mathematical_check": "PASS" if observed == expected else "FAIL",
        })
    print(json.dumps({
        "scope": "fixed developer examples, in-process",
        "runtime": runtime, "system": platform.system(), "examples": examples,
    }, indent=2, sort_keys=True))
    if any(case["mathematical_check"] == "FAIL" for case in examples):
        raise SystemExit("Arithmetic disagreed with a hand-derived expected value")


if __name__ == "__main__":
    main()
