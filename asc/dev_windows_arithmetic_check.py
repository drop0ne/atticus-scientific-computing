"""Independent fixed-fixture oracle for the Windows CPython native exit protocol."""
import hashlib

from .contracts import ContractError, MAX_REQUEST_BYTES, validate_exact


# SHA-256 of the exact UTF-8 requests produced by the reviewed 1000 ms
# examples in tools/run_arithmetic_examples.py. Expected scalar values below
# are hand-derived; neither the child encoder nor the arithmetic core is used.
_FIXTURES = {
    # 1/2 - 1/3 = (3 - 2)/6
    "add": ("c7a1e40ff02b16c527691fd95273e248978fb541cafc153333d1f4e2b5b44d49", 1, 6),
    # (-3/5) * (10/9) = -30/45
    "multiply": ("c62b46ec26764eba03ef840b66fcb74621c0b7e826918eabe71dd5d4ebd71093", -2, 3),
    # 4 / (-6/5) = -20/6
    "divide": ("eeede3cdd021d3cfa7d5f900cb7459f73de4a7720f5e1b1cb438bc4088746226", -10, 3),
    # 126 = 84 + 42, 84 = 2 * 42
    "gcd": ("a1b92ec62f279f8099a5533043c5b7d60c5b933bc85c52867db65b01bcdc67a3", 42, 1),
}


def _scalar(is_integer, numerator, denominator):
    if is_integer:
        return {"type": "integer", "value": str(numerator)}
    return {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}


def _decode_exit(code):
    """Read tag, biased signed numerator, positive denominator and scalar type."""
    # The tag is 0x45 and the high bit of the numerator byte is reserved.
    if type(code) is not int or not 0x45000000 <= code <= 0x457fffff:
        return None
    numerator = ((code >> 16) & 0xff) - 64
    denominator = (code >> 8) & 0xff
    kind = code & 0xff
    if kind not in (1, 2) or (kind == 2 and denominator != 1):
        return None
    value = _scalar(kind == 2, numerator, denominator)
    try:
        validate_exact(value)  # Reject denominator zero and noncanonical fractions.
    except ContractError:
        return None
    return value


def verify_fixed_result(kind, request_bytes, native_exit_code):
    """Check one of four dimensionless examples without executing arithmetic code.

    The broker supplies the case name, selected fixed request bytes and native
    process exit code. Hash at most MAX_REQUEST_BYTES. The frame carries only a
    scalar; provenance for the selected worker image/source is checked by the
    broker. A malformed frame or any mismatch returns FAIL with a reason code.
    """
    fixture = _FIXTURES.get(kind) if type(kind) is str else None
    record = {
        "status": "FAIL", "code": "UNKNOWN_FIXTURE", "expected": None, "observed": None,
        "fixture_sha256": None, "request_sha256": None, "worker_request_sha256": None,
    }
    if fixture is None:
        return record
    digest, numerator, denominator = fixture
    record.update(fixture_sha256=digest, expected=_scalar(kind == "gcd", numerator, denominator))
    if type(request_bytes) is not bytes or not 0 < len(request_bytes) <= MAX_REQUEST_BYTES:
        record["code"] = "INVALID_REQUEST_BYTES"
        return record
    record["request_sha256"] = hashlib.sha256(request_bytes).hexdigest()
    if record["request_sha256"] != digest:
        record["code"] = "FIXTURE_REQUEST_MISMATCH"
        return record
    record["observed"] = _decode_exit(native_exit_code)
    if record["observed"] is None:
        record["code"] = "INVALID_RESULT_FRAME"
    elif record["observed"] != record["expected"]:
        record["code"] = "MATHEMATICAL_MISMATCH"
    else:
        record.update(status="PASS", code=None)
    return record
