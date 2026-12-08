"""Portable reviewed scalar request bytes shared by the local and Windows interfaces."""
import json

from .contracts import decode_request, require
from .dev_windows_python_child import fixed_request

CASES = ("add", "multiply", "divide", "gcd", "wide", "division_zero", "overflow")


def transport_request(case):
    """Return the public synthetic request bytes for a named reviewed fixture."""
    require(type(case) is str and case in CASES, "Unknown transport fixture")
    if case in CASES[:4]:
        return fixed_request(case)
    request = decode_request(fixed_request("divide" if case == "division_zero" else "multiply"))
    request["request_id"] = "transport-" + case.replace("_", "-")
    if case == "division_zero":
        request["arguments"]["b"] = {"type": "integer", "value": "0"}
    elif case == "wide":
        request["arguments"] = {
            "a": {"type": "rational", "numerator": "-" + "9" * 60, "denominator": "2"},
            "b": {"type": "integer", "value": "1" + "0" * 60 + "1"},
        }
    else:
        request["arguments"] = {k: {"type": "integer", "value": "9" * 128} for k in ("a", "b")}
    return json.dumps(request, sort_keys=True, separators=(",", ":")).encode("utf-8")
