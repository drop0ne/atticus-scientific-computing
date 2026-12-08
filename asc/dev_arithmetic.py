"""Local exact arithmetic for reviewed developer inputs, revision 1."""
from math import gcd
from operator import add, mul, truediv

from .contracts import ContractError, MAX_DIGITS, decode_request, fields, require
from .evidence import exact_fraction


_RATIONAL_OPERATIONS = {
    "math.rational.add": add,
    "math.rational.multiply": mul,
    "math.rational.divide": truediv,
}
_COMPONENT_LIMIT = 10 ** MAX_DIGITS


class OutputLimitError(ContractError):
    """The reduced exact result exceeds the decimal component limit."""

    code = "OUTPUT_LIMIT_EXCEEDED"


def compute_trusted(payload: bytes) -> dict:
    """Evaluate one bounded, reviewed v0.1 request for development.

    Return a typed exact scalar. Raise ContractError for invalid inputs
    or unsupported operations, and OutputLimitError for an oversized
    reduced result. This in-process function does not isolate execution.
    """
    return _compute_validated(decode_request(payload))


def _compute_validated(request):
    """Use canonical scalar arguments from an already validated envelope."""
    require(request["capability_revision"] == "1", "Unsupported arithmetic revision")
    arguments = request["arguments"]
    fields(arguments, {"a", "b"})
    left, right = arguments["a"], arguments["b"]
    capability = request["capability_id"]
    if capability == "math.integer.gcd":
        require(left["type"] == right["type"] == "integer", "GCD requires integer operands")
        value = gcd(int(left["value"]), int(right["value"]))
        return {"type": "integer", "value": str(value)}

    operation = _RATIONAL_OPERATIONS.get(capability)
    require(operation is not None, "Unsupported development arithmetic operation")
    a, b = exact_fraction(left), exact_fraction(right)
    if capability == "math.rational.divide":
        require(b != 0, "Division requires a nonzero divisor")
    result = operation(a, b)
    if abs(result.numerator) >= _COMPONENT_LIMIT or result.denominator >= _COMPONENT_LIMIT:
        raise OutputLimitError(OutputLimitError.code)
    return {
        "type": "rational",
        "numerator": str(result.numerator),
        "denominator": str(result.denominator),
    }
