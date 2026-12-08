# Windows structured developer worker

`asc.dev_windows_transport.run_structured_trial` sends a reviewed, dimensionless arithmetic request to a confined CPython process on Windows x64. The worker computes the SHA-256 digest of the exact UTF-8 bytes it receives and returns a typed scalar or an error. JSON formatting matters to this digest. An integral rational still uses the rational encoding and denominator 1 when the operation is rational.

## Reproducing the evidence

Use a trusted checkout and the base Windows x64 installation of CPython 3.14.10 with the standard GIL. The account must be able to create the temporary AppContainer profile and configure the trial’s Job Object. Run from the checkout root.

```powershell
python tools/check_runtime.py
python -m unittest discover -s tests -p test_windows_structured_worker.py -v
python tools/run_windows_structured_worker.py
```

The last command emits a revision-bound JSON report. Check the platform, criterion, failed cases, and individual worker receipts. Linux runs the platform-refusal criterion. Native Windows receipts are required to reproduce computation and resource observations.

A developer can exercise one reviewed request directly from the checkout.

```python
import hashlib
from asc.dev_windows_transport import run_structured_trial, transport_request

payload = transport_request("add") + b"\n"
receipt = run_structured_trial(payload)
assert receipt["status"] == "SUCCESS", receipt["code"]
assert receipt["worker_request_sha256"] == hashlib.sha256(payload).hexdigest()
assert receipt["output"] == {"type": "rational", "numerator": "1", "denominator": "6"}
```

## Payloads, result and controls

The broker accepts bounded UTF-8 request bytes for reviewed fixtures. Trailing JSON whitespace is valid, and the digest covers it. The CI runner exercises a maximum-size 16,384-byte request. Unknown or malformed requests raise `ContractError` before a worker can process them. The `transport_request(name)` helper returns the canonical bytes for each reviewed synthetic request.

| Request name | Expected output or child error |
| --- | --- |
| `add`, `multiply`, `divide`, `gcd` | 1/6, −2/3, −10/3 and 42, respectively |
| `wide` | `−(10^60 − 1)(10^61 + 1) / 2`, with an exact negative numerator and denominator 2 |
| `division_zero` | `INVALID_OPERATION` |
| `overflow` | `OUTPUT_LIMIT_EXCEEDED` after exact evaluation finds that the reduced result exceeds 128 decimal digits |

Matched fixtures can use different legal JSON formatting. A completed arithmetic-error reply still carries the digest of the bytes the child read. Operands outside the reviewed fixtures have no execution entry point here.

The wire input consists of a four-byte little-endian length followed by the original bytes. The child signals readiness and returns a length-prefixed JSON reply containing its observed request digest, typed scalar or error, and control observations. The broker verifies both the reply and the mathematical result. A cancelled, timed-out or oversized response cannot supply a verified terminal digest.

Each attempted calculation uses a pinned interpreter, an AppContainer and a one-member Windows Job. Inspect the per-run PID, token, Job limits, measured usage, process exit state and source identities. The standard inputs request a 1,000 ms execution deadline and a 128 MiB memory limit. The trial enforces an output bound. Time spent provisioning or cleaning up belongs to the scope recorded in each receipt.

## Interpretation

| Observation | Scope |
| --- | --- |
| Broker and worker digests match | The child reported the exact tested request bytes in a verified reply. |
| Mathematical check passes | The typed scalar agrees with the independent expectation for that request. |
| Read or write access denial | Covers the particular path, access operation and process measured in the receipt. |
| Loopback observation | Covers the recorded local listener, address family, direction and attempt. A timeout alone leaves the network conclusion unresolved. |
| Missing prerequisite or inconclusive result | Follow the reported status, code and observations. Preserve the failing CI run beside subsequent evidence. |

This entry point is limited to trusted development. Production registration and untrusted execution remain held. Reuse the [fixed Windows arithmetic guide](WINDOWS_PYTHON_ARITHMETIC.md) to compare its exit-word fixture trials, and the [request contract](REQUEST_CONTRACT.md) for scalar encodings and validation.
