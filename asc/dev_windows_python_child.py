"""Four fixed Windows developer requests and their bounded scalar exit protocol."""
import json
import sys
from pathlib import Path

from asc.dev_arithmetic import compute_trusted


# A missing denominator denotes the integer wire type, also for GCD inputs.
_CASES = {
    "add": ("math.rational.add", (1, 2), (-1, 3)),
    "multiply": ("math.rational.multiply", (-3, 5), (10, 9)),
    "divide": ("math.rational.divide", (4, None), (-6, 5)),
    "gcd": ("math.integer.gcd", (-84, None), (126, None)),
}


def _operand(pair):
    numerator, denominator = pair
    if denominator is None:
        return {"type": "integer", "value": str(numerator)}
    return {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}


def fixed_request(case_id):
    """Reconstruct the exact bytes of one reviewed arithmetic example."""
    if type(case_id) is not str or case_id not in _CASES:
        raise ValueError("Unknown fixed case")
    capability, a, b = _CASES[case_id]
    request = {
        "schema_version": "0.1", "request_id": "example-" + case_id,
        "capability_id": capability, "capability_revision": "1",
        "arguments": {"a": _operand(a), "b": _operand(b)}, "precision": {"mode": "exact"},
        "assumptions": [], "limits": {"wall_time_ms": 1000, "memory_bytes": 134217728},
    }
    return json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _scalar_frame(value):
    """Encode the actual scalar for the four fixed examples; reject overflow."""
    if value["type"] == "integer":
        n, d, tag = int(value["value"]), 1, 2
    elif value["type"] == "rational":
        n, d, tag = int(value["numerator"]), int(value["denominator"]), 1
    else:
        raise ValueError("Unknown fixed result type")
    if not -64 <= n <= 63 or not 1 <= d <= 255:
        raise ValueError("Result outside trial exit protocol")
    return 0x45000000 | ((n + 64) << 16) | (d << 8) | tag


def main():
    """Admit only a pinned, read-only, isolated Windows runtime and fixed input."""
    if (sys.platform != "win32" or len(sys.argv) != 2 or sys.argv[1] not in _CASES
            or sys.version_info[:3] != (3, 14, 10) or sys.maxsize != 2**63 - 1
            or not all((sys.flags.isolated, sys.flags.no_site, sys.flags.dont_write_bytecode))):
        return 121
    root = Path(sys.executable).resolve().parent
    if (Path(__file__).resolve() != root / "asc" / "dev_windows_python_child.py"
            or {Path(path).resolve() for path in sys.path} != {root, root / "Lib"}):
        return 122
    # Request write access without changing the file. Only the explicit
    # Win32 access denial is sufficient. No file-create or deletion attempt.
    import _winapi
    try:
        handle = _winapi.CreateFile(__file__, 0x40000000, 7, 0, 3, 0, 0)
    except OSError as exc:
        if exc.winerror != 5:
            return 123
    else:
        _winapi.CloseHandle(handle)
        return 124
    return _scalar_frame(compute_trusted(fixed_request(sys.argv[1])))


if __name__ == "__main__":
    raise SystemExit(main())
