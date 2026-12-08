# Local mathematical interface, revision 1

Authorized developers can discover 20 exact operations, send a UTF-8 request, retain the returned JSON receipt and independently check its answer. This interface runs from a trusted checkout with the pinned CPython 3.14.10 x64 standard-GIL interpreter. Its supervised backend currently requires Linux x86-64, procfs, prlimit and the worker's complete per-run controls. Windows developers can use the separate direct kernel functions and reproduce the scoped Windows transport tests. The local CLI opens no network listener.

## Example

For the derivative of 1 + 3x², build a request whose coefficients are ordered from the constant term upward.

```python
from pathlib import Path
from asc.local import discover, execute, make_request, verify_result

def integer(value):
    return {"type": "integer", "value": str(value)}

p = {"type": "polynomial", "coefficients": [integer(1), integer(0), integer(3)]}
request = make_request("math.polynomial.differentiate", {"a": p},
                       request_id="quadratic-derivative", policy="standard")
Path("request.json").write_bytes(request)
receipt = execute(request)
if receipt["status"] == "SUCCESS":
    assert receipt["output"]["coefficients"] == [
        {"type": "rational", "numerator": "0", "denominator": "1"},
        {"type": "rational", "numerator": "6", "denominator": "1"},
    ]
    assert verify_result(request, receipt)["mathematical"] == "PASS"
```

From the same checkout, the following commands use that exact request file.

```sh
python -m asc.local discover
python -m asc.local run request.json > receipt.json
python -m asc.local verify request.json receipt.json
python tools/run_local_math_examples.py
```

Use `python -m asc.local run -` for standard input. Redirected output is one JSON object. Exit 0 means the requested check or operation passed, exit 1 means the operation produced no accepted result, and exit 2 means the input or command was invalid.

## Functions and wire contract

| Function | Behavior |
| --- | --- |
| `discover()` | Return the interface version, capability IDs and revisions, typed signatures, domain, verification method, supported host status, resource profiles and acceptance scope. The worker checks OS controls again before every computation. |
| `make_request(id, arguments, *, request_id="local", policy="standard", capability_revision="1")` | Return validated request bytes. IDs and policy names are case-sensitive. For a unary operation supply only `a`. For a binary operation supply both `a` and `b`. |
| `execute(payload, *, cancel=None)` | Run one request under the Linux worker. An optional local threading.Event requests cancellation. No caller supplies a program, expression, import, environment or service address. |
| `verify_result(payload, receipt)` | Verify the returned typed value against the original request and an independent mathematical method. Report byte binding and mathematical agreement separately from the unknown authenticity of an externally supplied receipt. |

The request schema is `ASC-LOCAL-1`, with a default capability revision of `1`, exact precision, dimensionless inputs and empty assumptions. Supply the original UTF-8 bytes to verification, including whitespace. The public v0.1 preview retains its own schema. Read the [scalar](DEVELOPER_ARITHMETIC.md), [polynomial](POLYNOMIALS.md) and [matrix](MATRICES.md) specifications for canonical representations, domains, error cases and algorithms. Local capabilities have no production registration. The locked [symbolic calculus trial](SYMBOLIC_CALCULUS_TRIAL.md) has a separate fixed input scope.

Requests are bounded to 16 KiB. Exact scalar components have at most 128 decimal digits. The interactive profile requests 1 second and standard requests 5 seconds. Both request 128 MiB. Handwritten requests may lower the budgets. The worker intersects limits with local policy, enforces an address-space ceiling and bounds output to 64 KiB. File and network access are denied inside the Linux computation. Receipt fields include the request and worker digests, runtime/source identity, observed controls, worker PID, elapsed time, peak resident memory, CPU use and byte counts. Resource limits describe the child. The supervisor also parses input and independently checks the bounded answer. [Worker semantics](DEVELOPER_WORKER.md)

Unknown capabilities, invalid encodings, nonempty assumptions and malformed requests raise `ContractError` in the SDK. A singular inverse or solve, division by zero, an oversized result, cancellation or unavailable controls produce a non-success receipt without an output. Exact results have separate mathematical, numerical, physical and empirical fields. Successful arithmetic does not establish physical or empirical validity.


## Reviewed scalar profile on Windows and Linux

The same SDK and CLI can transmit the seven reviewed scalar fixtures on Windows x64 and Linux x86-64. Select `reviewed-scalar` explicitly. `make_reviewed_request("add")` returns the original v0.1 request bytes. `execute(payload, profile="reviewed-scalar")` and `verify_result(payload, receipt, profile="reviewed-scalar")` preserve the exact bytes and native worker observations. Both profiles reject an out-of-scope input before invoking a computation.

```sh
python -m asc.local fixture add > reviewed.json
python -m asc.local run --profile reviewed-scalar reviewed.json > reviewed-receipt.json
python -m asc.local verify --profile reviewed-scalar reviewed.json reviewed-receipt.json
```

Use byte-preserving redirection or write the SDK bytes with `Path.write_bytes`. The Windows profile retains the same-process filesystem observations and the separate network hold. Its fixed diagnostic cases include the large signed rational, division by zero and a bounded output overflow. [Native Windows requirements](WINDOWS_STRUCTURED_WORKER.md)

## Replaying the archived solve

The [matrix solve receipt](../evidence/construction_001/local_matrix_solve.json) contains the original UTF-8 request, the full Linux worker receipt and an independently derived answer. With A = [[1, 2], [0, 1]] and B = [[2, 0], [1, 3]], the solution of AX = B is [[0, −6], [1, 3]]. The verifier checks that A is nonsingular and multiplies A by the candidate to recover both columns of B. Run `python -m unittest discover -s tests -p test_local_interface.py -v` on either platform to replay that check.

## Replaying normalized polynomial integration

The [archived CLI run](../evidence/construction_001/normalized_polynomial_integral.json) contains the original 519-byte request and the measured Linux worker receipt. It integrates `1/2 − 2x/3 + 3x³/5` to `x/2 − x²/3 + 3x⁴/20`. The independent checker rejects a changed constant of 1/7. Run the following from the repository root to check the saved result on either platform without launching a worker.

```python
import json
from pathlib import Path
from asc.local import verify_result

sample = json.loads(Path("evidence/construction_001/normalized_polynomial_integral.json").read_bytes())
request = sample["request_utf8"].encode("utf-8")
print(verify_result(request, sample["receipt"]))
```

## Exact definite integral and versioned solution certificates

Use `make_request("math.polynomial.integrate_definite", {"a": p, "lower": integer(0), "upper": integer(1)})` for a dimensionless scalar integral. The input may have degree 32. The result is a reduced rational even for reversed or equal endpoints. The reduced numerator and denominator each have at most 128 digits. For the polynomial x³², integration from zero to one returns 1/33. [Integral specification](POLYNOMIALS.md)

Use `make_request("math.matrix.solve_general", {"a": A, "b": b}, capability_revision="2")` for an independently checkable certificate. An inconsistent system returns an m × 1 column `inconsistency_witness`. Each column of A has zero dot product with this witness, while b has dot product one. Consistent systems return a null witness. The default revision 1 retains its original fields. Discovery exposes `supported_revisions` and the general solver’s `revision_contracts`. Both revisions use the same CLI run and verify commands above. [Matrix specification](MATRICES.md)

## General linear systems

Use `math.matrix.solve_general` with a rectangular or square matrix A and one right-hand-side column b. Discovery describes the `linear_solution` result type. A result can report UNIQUE, AFFINE or INCONSISTENT, with independently checked ranks. For a consistent system, read the particular solution and add arbitrary rational multiples of the supplied nullspace basis. For an invertible square matrix and multiple right-hand sides, use `math.matrix.solve`. [Exact matrix domains and examples](MATRICES.md)

The [general linear-system receipt](../evidence/construction_001/rectangular_linear_solve.json) contains the exact request bytes, supervised Linux output and independent replay. Its altered result omits a basis vector and fails the mathematical check with the original input digest intact.

The `windows-default-deny` candidate is discoverable and validates the seven reviewed scalar fixture values. Ordinary invocations return `PROFILE_NOT_ADMITTED`. Dedicated native diagnostics and the isolated peer procedure are in the [candidate guide](WINDOWS_DEFAULT_DENY_PROFILE.md).
