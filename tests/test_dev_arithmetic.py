"""Independent integer oracles for the trusted developer arithmetic harness."""
import json
import unittest

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError, compute_trusted
from asc.registry import preview_candidate_request


ADD = "math.rational.add"
MULTIPLY = "math.rational.multiply"
DIVIDE = "math.rational.divide"
GCD = "math.integer.gcd"


def integer(value):
    return {"type": "integer", "value": str(value)}


def rational(numerator, denominator):
    return {"type": "rational", "numerator": str(numerator), "denominator": str(denominator)}


def payload(operation, left, right, **overrides):
    request = {
        "schema_version": "0.1", "request_id": "dev-oracle",
        "capability_id": operation, "capability_revision": "1",
        "arguments": {"a": left, "b": right}, "precision": {"mode": "exact"},
        "assumptions": [], "limits": {"wall_time_ms": 1000, "memory_bytes": 67108864},
    }
    request.update(overrides)
    return json.dumps(request).encode("utf-8")


def compute(operation, left, right):
    return compute_trusted(payload(operation, left, right))


def euclidean(left, right):
    left, right = abs(left), abs(right)
    while right:
        left, right = right, left % right
    return left


def components(operand):
    if operand["type"] == "integer":
        return int(operand["value"]), 1
    return int(operand["numerator"]), int(operand["denominator"])


class DeveloperArithmeticTests(unittest.TestCase):
    def test_analytic_examples(self):
        cases = [
            (ADD, rational(-7, 12), rational(1, 4), rational(-1, 3)),
            (ADD, integer(-31), integer(31), rational(0, 1)),
            (MULTIPLY, rational(-3, 5), rational(-10, 9), rational(2, 3)),
            (DIVIDE, integer(5), rational(-2, 3), rational(-15, 2)),
            (DIVIDE, rational(0, 1), integer(-3), rational(0, 1)),
            (GCD, integer(0), integer(0), integer(0)),
            (GCD, integer(-84), integer(30), integer(6)),
        ]
        for operation, left, right, expected in cases:
            with self.subTest(operation=operation, left=left, right=right):
                self.assertEqual(compute(operation, left, right), expected)

    def test_rational_grid_via_integer_cross_products(self):
        operands = [integer(-7), integer(0), integer(3), rational(0, 1),
                    rational(5, 1), rational(-4, 7), rational(5, 6), rational(3, 8)]
        for left in operands:
            a, b = components(left)
            for right in operands:
                c, d = components(right)
                cases = [(ADD, a*d + b*c, b*d), (MULTIPLY, a*c, b*d)]
                if c:
                    cases.append((DIVIDE, a*d, b*c))
                for operation, expected_n, expected_d in cases:
                    with self.subTest(operation=operation, left=left, right=right):
                        result = compute(operation, left, right)
                        n, denominator = components(result)
                        self.assertEqual(result, rational(n, denominator))
                        self.assertGreater(denominator, 0)
                        self.assertEqual(euclidean(n, denominator), 1)
                        self.assertEqual(n * expected_d, denominator * expected_n)

    def test_gcd_grid_via_euclidean_algorithm(self):
        # Consecutive Fibonacci numbers exercise a long remainder chain.
        fib, next_fib = 0, 1
        for _ in range(600):
            fib, next_fib = next_fib, fib + next_fib
        values = [0, 1, -1, 30, -84, 10**127, -(10**128-1), fib, next_fib]
        for left in values:
            for right in values:
                with self.subTest(left=left, right=right):
                    self.assertEqual(compute(GCD, integer(left), integer(right)),
                                     integer(euclidean(left, right)))

    def test_distributivity_and_division_reversal(self):
        a, b, c = rational(-11, 7), rational(5, 6), rational(1, 8)
        self.assertEqual(compute(MULTIPLY, a, compute(ADD, b, c)),
                         compute(ADD, compute(MULTIPLY, a, b), compute(MULTIPLY, a, c)))
        self.assertEqual(compute(MULTIPLY, compute(DIVIDE, a, b), b), a)

    def test_final_components_at_limit_and_cross_cancellation(self):
        largest = 10**128 - 1
        x, reciprocal = rational(-largest, largest-1), rational(largest-1, largest)
        self.assertEqual(compute(ADD, integer(-largest), integer(0)), rational(-largest, 1))
        self.assertEqual(compute(ADD, rational(1, largest), integer(0)), rational(1, largest))
        self.assertEqual(compute(MULTIPLY, x, reciprocal), rational(-1, 1))
        self.assertEqual(compute(DIVIDE, x, x), rational(1, 1))
        self.assertEqual(compute(ADD, x, rational(largest, largest-1)), rational(0, 1))

    def test_unrepresentable_reduced_components_raise_explicit_error(self):
        largest = 10**128 - 1
        cases = [
            (ADD, integer(largest), integer(1)),
            (ADD, integer(-largest), integer(-1)),
            (ADD, rational(1, largest), rational(1, largest-1)),
            (MULTIPLY, integer(largest), integer(largest)),
            (MULTIPLY, rational(1, largest), rational(1, largest)),
            (DIVIDE, integer(largest), rational(1, largest)),
            (DIVIDE, rational(1, largest), integer(largest)),
        ]
        for operation, left, right in cases:
            with self.subTest(operation=operation, left=left, right=right):
                with self.assertRaises(OutputLimitError) as raised:
                    compute(operation, left, right)
                self.assertEqual(raised.exception.code, "OUTPUT_LIMIT_EXCEEDED")

    def test_reject_invalid_domain_request_and_input_encoding(self):
        bad = [
            payload(DIVIDE, integer(1), integer(0)),
            payload(DIVIDE, integer(-1), rational(0, 1)),
            payload(GCD, rational(4, 1), integer(3)),
            payload(GCD, integer(3), rational(4, 1)),
            payload(ADD, rational(2, 4), integer(0)),
            payload(ADD, rational(1, -4), integer(0)),
            payload(ADD, integer("01"), integer(0)),
            payload(ADD, integer(10**128), integer(0)),
            payload(ADD, integer(0), integer(0), arguments={"a": integer(1)}),
            payload(ADD, integer(0), integer(0), capability_revision="2"),
            payload("math.rational.subtract", integer(1), integer(1)),
            b"{}",
        ]
        for item in bad:
            with self.subTest(item=item):
                with self.assertRaises(ContractError) as raised:
                    compute_trusted(item)
                self.assertNotIsInstance(raised.exception, OutputLimitError)

    def test_public_preview_still_denies_executed_example(self):
        item = payload(ADD, integer(1), rational(1, 2))
        self.assertEqual(compute_trusted(item), rational(3, 2))
        result = preview_candidate_request(item)
        self.assertEqual(result["execution_status"], "UNAVAILABLE")
        self.assertIsNone(result["output"])
