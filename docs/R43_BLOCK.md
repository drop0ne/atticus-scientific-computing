# R43 • Direct block conditioning candidate

Developer-only source in an existing checkout. R42 is the accepted baseline. This proposal has no production, runtime dispatch, SDK or general producer privileges. The [registration](../research/r43_a01/REGISTRATION.md) precedes this implementation. Preserve the exact earlier registration hashes and sidecars. No sampling or continuation is provided.

## Evaluation

Use [the developer framing layer](../asc/block_wire.py) for canonical ASCII and [the proposal interface](../asc/block_provenance.py) for authenticated input checks. The caller retains the original root, signed observation words, ordered request digest, reviewed source/runtime and an external expected depth of one. An isolated reviewer must establish each claim before treating a proposal as evidence. The example below names caller inputs, with no default authority or arbitrary-file loading.

```python
from asc.block_provenance import produce_block

proposal = produce_block(request_bytes, measured_source_digest,
                         request_pin=authorized_request_digest,
                         source_pin=reviewed_source_digest)
```

Use only trusted dimensionless Gaussian or Student-t parents of dimension three or four with two distinct named observations. A finite positive definite parent and observed principal block are required. The [kernel](../asc/block_conditioning.py) works on the binary64 input grid using symmetric elimination and explicit ties-to-even packing. Student scatter and covariance carry separate semantics. Direct, exact scalar and stored scalar outputs are separate comparisons. The scalar [verification tool](../tools/block_scalar_check.py) is outside the proposal interface. See the [resource analysis](../research/r43_a01/RESOURCE_BOUND.md) for arithmetic, work and memory bounds. Bounds on integers do not certify runtime on other hosts.

The proposal status is OK or REFUSED. Keep the guard and category with every refusal. Do not replace a nonrepresentable value, singular input, unsupported domain, missing authorization or resource breach with a numeric answer. No tolerance or fallback path has been added. REV-R43-001 remains open for sensitivity of stored paths near singularity.

## Review

After independently comparing all required fields and identifying the actual invocation, retain the terminal receipt and external expected head separately. Use restore_block with that head and the registered plan to validate the request, event and terminal words in a new process. See [binding rules](../research/r43_a01/SUPPLEMENT.md). One block event and two scalar steps have different histories. No transaction, continuation, persistence guarantee or remote authority is implied. Keep all existing holds and the original 3,000 ms readiness gate.
