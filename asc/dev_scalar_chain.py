"""Trusted developer trial for one dimensionless, four-operation exact scalar composition."""
from fractions import Fraction
import hashlib
import json

from .contracts import ContractError, MAX_DIGITS, _decode_envelope, decode_request, fields, require, validate_exact
from .dev_arithmetic import OutputLimitError, compute_trusted


VERSION = "ASC-SCALAR-CHAIN-1"
CAPABILITY = "trial.scalar.gcd_affine_divide"
OPERATIONS = ("math.integer.gcd", "math.rational.multiply", "math.rational.add", "math.rational.divide")
PARAMETERS = ("left", "right", "multiplier", "addend", "divisor")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def decode(payload):
    """Validate a finite fixed plan; the wire provides only scalar operands and ceilings."""
    request = _decode_envelope(payload, VERSION, validate_exact)
    require(request["capability_id"] == CAPABILITY and request["capability_revision"] == "1"
            and request["assumptions"] == [], "Unsupported scalar composition")
    args = request["arguments"]
    fields(args, PARAMETERS)
    require(all(args[key]["type"] == "integer" for key in ("left", "right")), "GCD requires integers")
    return request


def make_request(arguments, *, request_id="scalar-chain", wall_time_ms=5000, memory_bytes=134217728):
    """Encode reviewed dimensionless operands. The limits apply to the whole worker."""
    payload = encode({"schema_version": VERSION, "capability_id": CAPABILITY, "capability_revision": "1",
                      "request_id": request_id, "precision": {"mode": "exact"}, "assumptions": [],
                      "limits": {"wall_time_ms": wall_time_ms, "memory_bytes": memory_bytes}, "arguments": arguments})
    decode(payload)
    return payload


def _leaf(request, outer_digest, index, previous):
    args = request["arguments"]
    left = args["left"] if index == 0 else previous
    right = args[PARAMETERS[index + 1]]
    return encode({"schema_version": "0.1", "request_id": f"chain-{outer_digest[:48]}-{index + 1}",
                   "capability_id": OPERATIONS[index], "capability_revision": "1", "precision": {"mode": "exact"},
                   "assumptions": [], "limits": request["limits"], "arguments": {"a": left, "b": right}})


def compute_chain(payload):
    """Run only the four reviewed scalar primitives, stopping at the first mathematical error."""
    request, outer = decode(payload), hashlib.sha256(payload).hexdigest()
    steps = []
    previous = None
    for index in range(len(OPERATIONS)):
        wire = _leaf(request, outer, index, previous)
        try:
            previous, code = compute_trusted(wire), None
        except OutputLimitError:
            previous, code = None, "OUTPUT_LIMIT_EXCEEDED"
        except ContractError:
            previous, code = None, "INVALID_OPERATION"
        steps.append({"request": wire.decode("ascii"), "request_sha256": hashlib.sha256(wire).hexdigest(),
                      "output": previous, "code": code})
        if code is not None:
            break
    return previous, code, {"steps": steps}


def _fraction(value):
    return (Fraction(int(value["value"])) if value["type"] == "integer"
            else Fraction(int(value["numerator"]), int(value["denominator"])))


def _error_proved(leaf, code):
    args, operation = leaf["arguments"], leaf["capability_id"]
    a, b = _fraction(args["a"]), _fraction(args["b"])
    if code == "INVALID_OPERATION":
        return operation == "math.rational.divide" and b == 0
    if code != "OUTPUT_LIMIT_EXCEEDED" or operation == "math.integer.gcd":
        return False
    if operation == "math.rational.divide" and b == 0:
        return False
    if operation == "math.rational.multiply":
        numerator, denominator = a.numerator * b.numerator, a.denominator * b.denominator
    elif operation == "math.rational.add":
        numerator, denominator = a.numerator * b.denominator + b.numerator * a.denominator, a.denominator * b.denominator
    else:
        numerator, denominator = a.numerator * b.denominator, a.denominator * b.numerator
    reduced = Fraction(numerator, denominator)
    bound = 10 ** MAX_DIGITS
    return abs(reduced.numerator) >= bound or reduced.denominator >= bound


def verify_chain(payload, output, code, observations):
    """Rebuild leaf bytes from verified predecessors; certify success or the first domain/size failure."""
    from .dev_worker import _check_math
    request, outer = decode(payload), hashlib.sha256(payload).hexdigest()
    fields(observations, {"steps"})
    steps = observations["steps"]
    require(type(steps) is list and 1 <= len(steps) <= len(OPERATIONS), "Invalid composition length")
    previous = None
    for index, step in enumerate(steps):
        fields(step, {"request", "request_sha256", "output", "code"})
        wire = _leaf(request, outer, index, previous)
        require(step["request"] == wire.decode("ascii") and step["request_sha256"] == hashlib.sha256(wire).hexdigest(),
                "Composition step input or predecessor mismatch")
        leaf = decode_request(wire)
        if step["code"] is not None:
            require(index + 1 == len(steps) and code == step["code"] and output is None and step["output"] is None
                    and _error_proved(leaf, code), "Unverified composition error")
            return True
        require(_check_math(leaf, step["output"]), "Unverified composition intermediate")
        previous = step["output"]
    require(len(steps) == len(OPERATIONS) and code is None and output == previous, "Incomplete composition output")
    return True


def execute(payload, *, cancel=None):
    """Run a trusted fixed-form composition under the existing Linux developer worker controls."""
    from .dev_worker import _run
    return _run("scalar_chain", payload, cancel)
