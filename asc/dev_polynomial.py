"""Bounded univariate polynomial arithmetic and an independent exact verifier."""
from fractions import Fraction
from itertools import zip_longest
from math import lcm

from .contracts import ContractError, MAX_DIGITS, require, validate_exact
from .dev_arithmetic import OutputLimitError


MAX_DEGREE = 32
_COMPONENT_LIMIT = 10 ** MAX_DIGITS
_OPERATIONS = ("add", "subtract", "multiply", "differentiate", "evaluate", "integrate")


def _pair(value, rational_only=False):
    """Read one bounded ASC scalar as integer numerator and positive denominator."""
    require(type(value) is dict and len(value) <= 3, "Invalid polynomial scalar")
    validate_exact(value)
    if value["type"] == "integer":
        require(not rational_only, "Polynomial results require rational encoding")
        return int(value["value"]), 1
    return int(value["numerator"]), int(value["denominator"])


def _coefficients(polynomial, rational_only=False):
    require(type(polynomial) is dict and len(polynomial) == 2
            and polynomial.get("type") == "polynomial", "Expected a typed polynomial")
    terms = polynomial.get("coefficients")
    require(type(terms) is list and 1 <= len(terms) <= MAX_DEGREE + 1, "Invalid polynomial length")
    pairs = [_pair(term, rational_only) for term in terms]
    require(len(pairs) == 1 or pairs[-1][0] != 0, "Trailing zero polynomial coefficient")
    return pairs


def _operands(operation, a, b):
    require(type(operation) is str and operation in _OPERATIONS, "Unknown polynomial operation")
    left = _coefficients(a)
    if operation in ("differentiate", "integrate"):
        require(b is None, f"{operation} takes one operand")
        return left, None
    if operation == "evaluate":
        return left, _pair(b)
    return left, _coefficients(b)


def _encode(value):
    if abs(value.numerator) >= _COMPONENT_LIMIT or value.denominator >= _COMPONENT_LIMIT:
        raise OutputLimitError(OutputLimitError.code)
    return {"type": "rational", "numerator": str(value.numerator), "denominator": str(value.denominator)}


def compute_polynomial(operation, a, b=None):
    """Apply a reviewed operation in Q[x] to trusted ASC values, with maximum degree 32.

    Coefficients ascend in degree. Differentiation and normalized integration take only a.
    Integration returns the unique primitive with zero constant term. Evaluation takes
    a rational point b. Binary operations take two polynomials. Malformed inputs
    raise ContractError; unrepresentable reduced results raise OutputLimitError.
    """
    left_pairs, right_pairs = _operands(operation, a, b)
    left = [Fraction(*term) for term in left_pairs]
    if operation == "evaluate":
        point = Fraction(*right_pairs)
        result = Fraction(0)
        for coefficient in reversed(left):
            result = result * point + coefficient
        return _encode(result)
    if operation == "integrate":
        if len(left) > MAX_DEGREE:
            raise OutputLimitError(OutputLimitError.code)
        coefficients = [Fraction(0)] + [value / power for power, value in enumerate(left, start=1)]
    elif operation == "differentiate":
        coefficients = [degree * left[degree] for degree in range(1, len(left))]
    else:
        right = [Fraction(*term) for term in right_pairs]
        if operation == "multiply":
            degree = len(left) + len(right) - 2
            # The leading coefficients of nonzero canonical polynomials cannot cancel.
            if degree > MAX_DEGREE:
                raise OutputLimitError(OutputLimitError.code)
            coefficients = [Fraction(0)] * (degree + 1)
            for i, first in enumerate(left):
                for j, second in enumerate(right):
                    coefficients[i + j] += first * second
        else:
            sign = 1 if operation == "add" else -1
            coefficients = [x + sign * y for x, y in zip_longest(left, right, fillvalue=0)]
    while len(coefficients) > 1 and not coefficients[-1]:
        coefficients.pop()
    return {"type": "polynomial", "coefficients": [_encode(c) for c in coefficients or [Fraction(0)]]}


def _integer_form(pairs):
    """Clear denominators once, keeping an integer polynomial and positive scale."""
    scale = lcm(*(denominator for _, denominator in pairs))
    return [n * (scale // d) for n, d in pairs], scale


def _at_integer(coefficients, point):
    return sum(c * point ** i for i, c in enumerate(coefficients))


def _slope_at(coefficients, point):
    """Differentiate Horner's recurrence at one point, without forming derivative coefficients."""
    value = slope = 0
    for coefficient in reversed(coefficients):
        slope = slope * point + value
        value = value * point + coefficient
    return slope


def verify_polynomial(operation, a, b, output):
    """Return whether the canonical result satisfies the bounded exact identity.

    The verifier uses only integer arithmetic after validating the encodings.
    For integration check the constant and derivative coefficient identities directly.
    For other polynomial outputs it tests d+1 distinct points under a checked degree
    bound d. Evaluation uses a homogeneous power sum, independently of Horner's rule.
    """
    try:
        left_pairs, right_pairs = _operands(operation, a, b)
        if operation == "evaluate":
            numerator, denominator = _pair(output, rational_only=True)
        else:
            output_pairs = _coefficients(output, rational_only=True)
    except ContractError:
        return False
    if operation == "integrate":
        if output_pairs[0][0] != 0:
            return False
        # Missing powers represent zero, including the derivative of the zero polynomial.
        terms = zip_longest(left_pairs, output_pairs[1:], fillvalue=(0, 1))
        for power, ((p_num, p_den), (f_num, f_den)) in enumerate(terms, start=1):
            if power * f_num * p_den != p_num * f_den:
                return False
        return True

    left, left_scale = _integer_form(left_pairs)
    if operation == "evaluate":
        p, q = right_pairs
        degree = len(left) - 1
        homogeneous = sum(c * p**i * q**(degree-i) for i, c in enumerate(left))
        return homogeneous * denominator == numerator * left_scale * q**degree

    observed, observed_scale = _integer_form(output_pairs)
    if operation == "differentiate":
        degree = max(0, len(left) - 2)
        if len(observed) - 1 > degree:
            return False
        return all(_slope_at(left, t) * observed_scale == _at_integer(observed, t) * left_scale
                   for t in range(degree + 1))

    right, right_scale = _integer_form(right_pairs)
    degree = (len(left) + len(right) - 2 if operation == "multiply"
              else max(len(left), len(right)) - 1)
    if degree > MAX_DEGREE or len(observed) - 1 > degree:
        return False
    for t in range(degree + 1):
        x, y = _at_integer(left, t), _at_integer(right, t)
        if operation == "multiply":
            expected = x * y
        elif operation == "add":
            expected = x * right_scale + y * left_scale
        else:
            expected = x * right_scale - y * left_scale
        if expected * observed_scale != _at_integer(observed, t) * left_scale * right_scale:
            return False
    return True
