# Exact univariate polynomial arithmetic

The developer API represents a polynomial in one dimensionless variable over the rational numbers. The pure functions use the Python standard library. The first two functions below live in `asc.dev_polynomial`. The definite-integral functions live in `asc.dev_definite_integral`.

| Function | Inputs | Return |
| --- | --- | --- |
| `compute_polynomial(operation, a, b=None)` | A fixed operation name and typed operands | A new typed polynomial, or a typed rational for evaluation |
| `verify_polynomial(operation, a, b, output)` | The same operation and operands, plus a candidate output | A Boolean for exact agreement in this domain. Pass `None` as `b` for either unary operation. Malformed inputs and outputs return `False`. |
| `integrate_definite(a, lower, upper)` | One polynomial and two exact scalar endpoints | A reduced rational giving the oriented integral |
| `verify_definite_integral(a, lower, upper, output)` | The same polynomial and endpoints, plus a proposed rational | A Boolean indicating exact agreement with the integral |

## Representation and operations

A polynomial has exactly the fields `type` and `coefficients`. Its type is `"polynomial"`. The list starts at the constant coefficient and ends at the highest nonzero coefficient. Interior zeroes represent missing powers. The zero polynomial has a single zero coefficient. Inputs accept ASC typed integers and reduced rationals with positive denominators. Outputs use reduced rationals even for integral coefficients or values.

| Capability ID | Pure function operation | Additional operands | Result |
| --- | --- | --- | --- |
| `math.polynomial.add` | `add` | Polynomial | Sum |
| `math.polynomial.subtract` | `subtract` | Polynomial | First polynomial minus second |
| `math.polynomial.multiply` | `multiply` | Polynomial | Product |
| `math.polynomial.differentiate` | `differentiate` | Omitted or `None` | First formal derivative |
| `math.polynomial.integrate` | `integrate` | Omitted or `None` | Unique antiderivative with zero constant term |
| `math.polynomial.integrate_definite` | `integrate_definite(a, lower, upper)` | Exact `lower` and `upper` bounds | Oriented scalar integral |
| `math.polynomial.evaluate` | `evaluate` | Typed scalar | Exact value at the supplied point |

This complete example multiplies `1 + 2x` by `1 - x`, then evaluates the product at one half. Its coefficients are `1, 1, -2`, and its value there is one.

```python
from asc.dev_polynomial import compute_polynomial, verify_polynomial

def integer(n):
    return {"type": "integer", "value": str(n)}

p = {"type": "polynomial", "coefficients": [integer(1), integer(2)]}
q = {"type": "polynomial", "coefficients": [integer(1), integer(-1)]}
product = compute_polynomial("multiply", p, q)
assert verify_polynomial("multiply", p, q, product)

point = {"type": "rational", "numerator": "1", "denominator": "2"}
value = compute_polynomial("evaluate", product, point)
assert value == {"type": "rational", "numerator": "1", "denominator": "1"}
assert verify_polynomial("evaluate", product, point, value)
```

## Normalized antiderivative

For a polynomial with rational coefficients, integration returns the unique polynomial whose derivative is the input and whose value at zero is zero. At output power `k ≥ 1`, the coefficient is the input coefficient at power `k − 1` divided by `k`. For example, integrating `−2 + x²` produces `−2x + x³/3`, encoded as the reduced rational coefficients `[0/1, −2/1, 0/1, 1/3]`. Integrating the zero polynomial returns the canonical singleton `[0/1]`.

A degree-31 input can produce a degree-32 result. Any canonical input of degree 32 has a nonzero leading coefficient and its primitive exceeds the degree bound. The component digit limit applies after each rational division is reduced. The function raises `OutputLimitError` if a reduced numerator or denominator exceeds 128 decimal digits.

The verifier independently checks the zero constant and uses only integer cross-products. If the input coefficient is `a/b` and the proposed output coefficient at the next power is `n/d`, then `k × n × b = a × d` must hold. It includes missing or additional powers as zero terms. These identities cover the whole polynomial and leave no free integration constant. Computation and verification each require a linear number of bounded rational or integer operations.

## Definite integral

`math.polynomial.integrate_definite` revision `1` takes exactly the arguments `a`, `lower` and `upper`. All three are dimensionless. Ascending and descending intervals are valid. Swapping endpoints changes the sign, and equal endpoints return `0/1`. Degree 32 is supported. For example, integrating $x^{32}$ from $0$ to $1$ returns $1/33$.

```python
from asc.dev_definite_integral import integrate_definite, verify_definite_integral

zero = {"type": "integer", "value": "0"}
one = {"type": "integer", "value": "1"}
p = {"type": "polynomial", "coefficients": [zero] * 32 + [one]}
result = integrate_definite(p, zero, one)
assert result == {"type": "rational", "numerator": "1", "denominator": "33"}
assert verify_definite_integral(p, zero, one, result)
```

The producer evaluates the primitive at each endpoint with exact rational Horner arithmetic. It reduces their difference before applying the 128-digit scalar limit. Intermediate primitive values and coefficients can exceed the wire bound. For example, integrating $x$ from $N$ to $N+1$ with $N=10^{90}$ yields $(2N+1)/2$, which fits the scalar contract. An oversized reduced result raises `OutputLimitError`.

The verifier checks a separate integer identity. For a degree $m-1$ polynomial, write the coefficient of $x^{k-1}$ as $n_k/d_k$. Write the endpoints as $L/s$ and $H/s$ over their least common positive denominator, and set $t=\operatorname{lcm}_{1\leq k\leq m}(k d_k)$. A canonical candidate $u/v$ is correct exactly when

$$u\,t\,s^m = v \sum_{k=1}^m n_k\frac{t}{k d_k}\,(H^k-L^k)\,s^{m-k}.$$

This follows by integrating each monomial exactly. The verifier evaluates integer powers directly, including the endpoint signs. The producer uses a linear number of rational operations. The verifier uses one integer-power term per coefficient, with exponents at most 33. Operation cost also depends on integer bit lengths. Malformed operands or candidate encodings yield `False` in the verifier.

## Bounds and errors

The maximum degree is 32. Inputs therefore have 1 through 33 coefficients. Each integer, numerator magnitude and positive denominator has at most 128 decimal digits. Extra fields, empty lists, trailing zeroes on a nonconstant polynomial, unreduced input fractions, invalid operations and incorrect operand types raise `asc.contracts.ContractError`. A reduced result that exceeds either the degree or scalar component limit raises `asc.dev_arithmetic.OutputLimitError` with code `OUTPUT_LIMIT_EXCEEDED`. For example, the product of two degree-20 nonzero polynomials exceeds the degree limit. Producing the exact derivative of a valid degree-two input can also exceed the coefficient limit.

The implementation uses `fractions.Fraction` with exact reduction. It checks final coefficient bounds after cancellations. Product degree can be checked before multiplication because the leading terms of two nonzero rational polynomials have a nonzero product. The bounds govern mathematical inputs and results. The caller's serialized request, process and time budgets apply separately when using a worker.

## Verification and cost

Addition and subtraction combine like powers. Multiplication uses coefficient convolution. Differentiation scales coefficient `i` by its power `i` and shifts it down one place. Evaluation uses Horner's rule. Addition, subtraction, differentiation and evaluation use a linear number of scalar operations in the degree. Convolution uses a quadratic number with bounded integer operands and intermediates.

For addition, subtraction, multiplication, differentiation and evaluation, the independent verifier clears denominators to obtain integer coefficient lists. For a polynomial output it determines an upper bound `d` on the possible degree and checks the proposed degree first. It then compares exact scaled values at the `d + 1` integers from zero through `d`. A nonzero polynomial over the rationals with degree at most `d` has at most `d` distinct roots. Agreement at every tested point therefore establishes the polynomial identity in this representation. The derivative check differentiates Horner's recurrence at each point. For scalar evaluation the verifier computes the direct power sum with integer numerators and a common denominator. This verifies the mathematical value. Platform enforcement and physical or empirical evidence have separate records.

Run the polynomial regression suite from the checkout using the pinned interpreter.

```sh
python -m unittest discover -s tests -p test_dev_polynomial.py -v
python -m unittest discover -s tests -p test_definite_integral.py -v
```

The tests cover worked fractions, cancellation, degree and coefficient limits, malformed structures, evaluation, the product rule and a false cubic answer that agrees at three points.

The definite-integral tests compare every small cubic on two rational intervals with the exact Simpson identity. They also exercise degree 32, reversed and equal bounds, cancellation of oversized intermediate terms and both kinds of final component overflow.

Run `python tools/run_exact_kernel_examples.py` to reproduce the direct polynomial and matrix examples with typed observed and expected outputs.
