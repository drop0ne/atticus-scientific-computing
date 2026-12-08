# Exact arithmetic for trusted development

The internal function `asc.dev_arithmetic.compute_trusted(payload: bytes) -> dict`
evaluates a single dimensionless operation on two exact scalars. Call it from a
local test with reviewed synthetic inputs. The in-process function provides
operand and result-size bounds. Worker isolation is tracked separately in the [construction packet](WORKSPACE_CONSTRUCTION_001.md). The production registry is empty.

## Input and output

Supply one [v0.1 request](REQUEST_CONTRACT.md) with capability revision
`"1"`, arguments `a` and `b`, and exact precision. Operation names are
fixed in the implementation. Assumption text is inert metadata.

| Capability ID | Operand encodings | Result | Domain |
| --- | --- | --- | --- |
| `math.rational.add` | Integer or rational | Reduced rational sum | All valid operands |
| `math.rational.multiply` | Integer or rational | Reduced rational product | All valid operands |
| `math.rational.divide` | Integer or rational | Reduced rational quotient, `a / b` | Nonzero `b` |
| `math.integer.gcd` | Integers | Nonnegative integer GCD | Includes `gcd(0, 0) = 0` |

Each input integer, numerator and denominator is a canonical ASCII decimal
string of at most 128 digits, excluding its sign. Input fractions must already
be reduced and have positive denominators. All three rational operations
return the rational encoding even when the denominator is one.

**Result bound.** Compute the exact result and reduce it first. If the
magnitude of either reduced component exceeds 128 digits, raise
`OutputLimitError` with code `OUTPUT_LIMIT_EXCEEDED` and return no value.
For example, multiplying two 128-digit integers can overflow this encoding,
while dividing a 128-digit integer by itself gives the admissible result
`1/1`. There is no rounding or saturation. Other malformed requests,
unsupported operations or revisions, argument mismatches and zero divisors
raise `asc.contracts.ContractError`.

The standard library provides `fractions.Fraction` for reduced rational
arithmetic and `math.gcd` for integers. With input components bounded by
`d = 128` digits, intermediate products have at most `2d` digits and a sum
of two products has at most `2d + 1`. The main costs are integer multiplication
and GCD on these bounded operands.

## Run a synthetic example

From the repository root, run this with the project's pinned interpreter.

```python
import json
from asc.dev_arithmetic import compute_trusted

request = {
    "schema_version": "0.1",
    "request_id": "example-add",
    "capability_id": "math.rational.add",
    "capability_revision": "1",
    "arguments": {
        "a": {"type": "rational", "numerator": "1", "denominator": "2"},
        "b": {"type": "rational", "numerator": "-1", "denominator": "3"},
    },
    "precision": {"mode": "exact"},
    "assumptions": [],
    "limits": {"wall_time_ms": 1000, "memory_bytes": 134217728},
}
assert compute_trusted(json.dumps(request).encode("utf-8")) == {
    "type": "rational", "numerator": "1", "denominator": "6"
}
```

The return value is a scalar only. A measured execution and a check against
an independent mathematical oracle each require their own evidence.

The [four-example runner](../tools/run_arithmetic_examples.py) runs one
hand-calculated example per operation in the pinned interpreter. It emits
one JSON report containing the runtime shared by all examples, each exact
UTF-8 request string and its SHA-256, and the expected and observed typed
scalars. A mismatch produces a failing exit status. To save a copy, run:

```sh
python tools/run_arithmetic_examples.py > arithmetic-examples.json
```

To repeat the arithmetic verification, run the following from the checkout.
The tests compare rational results by integer cross multiplication and GCDs
by Euclidean division. They also exercise signed inputs, cross-cancellation,
overflow after reduction, domain errors and production-preview behavior.

```sh
python -m unittest discover -s tests -p test_dev_arithmetic.py -v
```
