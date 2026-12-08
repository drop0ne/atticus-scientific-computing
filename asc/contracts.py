"""ASC v0.1 bounded request-validation prototype. No backend execution."""
import json
import math
import re

MAX_REQUEST_BYTES = 16384
MAX_DIGITS = 128
MAX_ARGUMENTS = 32
MAX_ASSUMPTIONS = 16
MAX_ASSUMPTION_LENGTH = 256
MAX_WALL_TIME_MS = 30000
MAX_MEMORY_BYTES = 536870912

class ContractError(ValueError):
    """A malformed, unsupported, or out-of-policy request."""

def require(condition, message):
    if not condition:
        raise ContractError(message)

def unique_object(pairs):
    """Reject duplicate keys at every object nesting level."""
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON field")
        result[key] = value
    return result

def reject_number(value):
    """No JSON floating-point or nonfinite numbers in this contract."""
    raise ContractError("Unsupported JSON number")

def bounded_json_int(value):
    """Only small JSON integers are needed for resource requests."""
    require(len(value.lstrip("-")) <= 9, "JSON integer too long")
    return int(value)

def fields(value, expected):
    require(type(value) is dict and set(value) == set(expected), "Invalid object fields")

def identifier(value, pattern):
    require(type(value) is str and re.fullmatch(pattern, value) is not None, "Invalid identifier")

def integer_text(value, positive=False):
    """Parse a bounded canonical ASCII integer string; never evaluate source."""
    pattern = r"[1-9][0-9]{0,127}" if positive else r"(?:0|-?[1-9][0-9]{0,127})"
    require(type(value) is str and len(value) <= MAX_DIGITS + 1 and re.fullmatch(pattern, value) is not None,
            "Invalid exact integer encoding")
    return int(value)

def validate_exact(value):
    """Validate typed integer or reduced rational, with positive denominator."""
    require(type(value) is dict, "Expected typed exact value")
    if value.get("type") == "integer":
        fields(value, {"type", "value"})
        integer_text(value["value"])
    elif value.get("type") == "rational":
        fields(value, {"type", "numerator", "denominator"})
        numerator = integer_text(value["numerator"])
        denominator = integer_text(value["denominator"], positive=True)
        require(math.gcd(numerator, denominator) == 1, "Rational must be reduced")
    else:
        raise ContractError("Unsupported exact value type")

def decode_request(payload):
    """Decode bounded UTF-8 JSON bytes; validate only, never dispatch.

    Limits in a request are proposed ceilings. No memory sandbox, runtime
    deadline, backend access, or scientific execution is provided here.
    Returns a validated data object or raises ContractError.
    """
    return _decode_envelope(payload, "0.1", validate_exact)


def _decode_envelope(payload, version, validate_argument):
    """Read the common bounded fields before applying a local argument contract."""
    require(type(payload) is bytes and 0 < len(payload) <= MAX_REQUEST_BYTES, "Invalid request byte length")
    try:
        request = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_object,
                             parse_float=reject_number, parse_constant=reject_number,
                             parse_int=bounded_json_int)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Malformed JSON or unsupported nesting") from exc
    fields(request, {"schema_version", "request_id", "capability_id", "capability_revision",
                     "arguments", "precision", "assumptions", "limits"})
    require(request["schema_version"] == version, "Unsupported schema version")
    identifier(request["request_id"], r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
    identifier(request["capability_id"], r"[a-z][a-z0-9_]{0,31}(?:\.[a-z][a-z0-9_]{0,31}){1,3}")
    identifier(request["capability_revision"], r"[1-9][0-9]{0,8}")
    arguments = request["arguments"]
    require(type(arguments) is dict and len(arguments) <= MAX_ARGUMENTS, "Invalid argument collection")
    for key, value in arguments.items():
        identifier(key, r"[A-Za-z_][A-Za-z0-9_]{0,63}")
        validate_argument(value)
    fields(request["precision"], {"mode"})
    require(request["precision"]["mode"] == "exact", "Only exact precision is supported")
    assumptions = request["assumptions"]
    require(type(assumptions) is list and len(assumptions) <= MAX_ASSUMPTIONS, "Invalid assumptions")
    for item in assumptions:
        require(type(item) is str and 0 < len(item) <= MAX_ASSUMPTION_LENGTH, "Invalid assumption")
        require(not any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in item), "Invalid assumption characters")
    limits = request["limits"]
    fields(limits, {"wall_time_ms", "memory_bytes"})
    for key, ceiling in (("wall_time_ms", MAX_WALL_TIME_MS), ("memory_bytes", MAX_MEMORY_BYTES)):
        require(type(limits[key]) is int and 0 < limits[key] <= ceiling, "Invalid requested resource ceiling")
    return request

def preview_request(payload):
    """Return a deterministic unavailable result; no capability is registered."""
    request = decode_request(payload)
    return {
        "schema_version": "0.1",
        "request_id": request["request_id"],
        "capability_id": request["capability_id"],
        "capability_revision": request["capability_revision"],
        "execution_status": "UNAVAILABLE",
        "output": None,
        "error": {"code": "CAPABILITY_NOT_REGISTERED", "message": "No approved capability"},
        "checks": {key: "NOT_RUN" for key in ("mathematical", "numerical", "physical", "empirical")},
        "evidence": [],
        "limitations": ["Request validation only; no backend or resource sandbox was executed"]
    }
