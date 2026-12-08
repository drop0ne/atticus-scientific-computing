# Four exact scalar operations in one Linux worker

The R33 developer trial evaluates one fixed, dimensionless plan. It uses the existing exact scalar implementations in one supervised process. The R31 client builds four separate supervised SDK requests and passes each verified output to the next request. Both paths compute the same four intermediates.

| Step | R31 inputs | Verified value |
| --- | --- | --- |
| Integer GCD | −84, 30 | 6 |
| Multiply | 6, −7/15 | −14/5 |
| Add | −14/5, 11/6 | −29/30 |
| Divide | −29/30, −29/14 | 7/15 |

## Trial interface

`asc.dev_scalar_chain.make_request(arguments, *, request_id, wall_time_ms, memory_bytes)` returns exact UTF-8 bytes for `ASC-SCALAR-CHAIN-1`, capability `trial.scalar.gcd_affine_divide`, revision 1. Supply typed integers as `left` and `right`, and canonical typed integers or reduced rational values as `multiplier`, `addend` and `divisor`. The digit limit is 128 per scalar component. The plan fixes operation order and argument routing at construction time. The wire accepts an empty assumptions list and exact precision. The ordinary SDK catalog and public dispatch do not expose this trial.

`asc.dev_scalar_chain.execute(payload, *, cancel=None)` returns a scoped developer receipt. Cancellation uses a local event. The input limit is 16,384 bytes. A single effective deadline of at most 5 seconds, 128 MiB address-space ceiling and 65,536-byte result ceiling govern all four operations together. Each separate R31 call has its own limits. The worker applies its existing seccomp, no-new-privileges, filesystem, network and process-creation checks. The supervisor verifies the readiness frame and source identity before sending this plan. It kills and reaps the private process group and closes its pipes on all launched paths.

Each completed step records the exact v0.1 leaf request, SHA-256, typed output or error. Its request ID has a fixed chain prefix, the first 48 hexadecimal characters of the outer digest and the one-based step index. Both the outer and leaf receipts retain full SHA-256 digests. Its left operand comes from the preceding computed step, except for the initial GCD. The input byte digest in the terminal receipt covers the original outer wire, including whitespace. `verify_chain(payload, output, code, observations)` rebuilds every leaf from the outer bytes and the preceding verified result. It checks the typed scalar using Euclid or integer cross-products. The final R31 fixture also has a separate fixed mathematical certificate. A zero divisor produces `INVALID_OPERATION`. A reduced component outside the digit bound produces `OUTPUT_LIMIT_EXCEEDED` at that step. Either refusal ends the sequence and withholds the outer output. Memory, deadline, cancellation and bootstrap failures can end the worker before a terminal transcript exists.

## Recorded comparison

Three paired repetitions at commit `b44a658c06171397e2f11d8b078fcf42012db127` on Debian 13 x86-64, Linux 6.18.64 and standard-GIL CPython 3.14.10 yielded the following local medians. Each path returned all four expected intermediate values. Each measured process exited and was reaped. The two additional workers returned the expected zero-divisor and intermediate-overflow errors. [Original measured report](../evidence/scalar_chain_001/local.json)

| Metric | Four supervised SDK calls | One fixed-plan worker |
| --- | ---: | ---: |
| Positive-workflow launches across three pairs | 12 | 3 |
| End-to-end time per workflow, including final certificate | 342.672 ms | 106.969 ms |
| External verification time per workflow | 0.292 ms | 0.194 ms |
| Highest child RSS per workflow | 20,598,784 bytes | 20,598,784 bytes |

The one-worker median launch-to-verified-readiness interval was 81.952 ms, the following exchange interval was 1.576 ms, and reap plus pipe closure was 0.070 ms. These independently aggregated phase medians describe worker time. End-to-end also includes supervisor processing after reaping and client work. Three pairs on one host do not establish a general speed or memory guarantee. The 79,560 original bytes, including the final LF, have SHA-256 `8fd1bf24db2bba33da5871a85ae898bc549d65b5ac20bd9378f69fe009fb60e5`.

## Measure and replay

Use a clean checkout and the pinned CPython on a supported Linux x86-64 host. Supply a new output filename.

```sh
python tools/run_scalar_chain_comparison.py --repeats 3 --output /tmp/asc-scalar-comparison.json
python tools/verify_scalar_chain_comparison.py /tmp/asc-scalar-comparison.json --require-clean --expected-revision "$(git rev-parse HEAD)"
```

For the archived result, use the source at `b44a658c06171397e2f11d8b078fcf42012db127` and pass the original JSON file from the evidence checkout to its verifier with `--require-clean --expected-revision b44a658c06171397e2f11d8b078fcf42012db127`. The source revision precedes the commit that archives the report.

Each paired sample uses four actual worker PIDs versus one. Two additional single-worker controls exercise division by zero and intermediate overflow. The run alternates which route goes first. Reports contain the original requests and receipts, exact source hashes, host/runtime metadata and individual nanosecond durations. Offline verification recomputes the math, source bindings, native receipt structure, launch counts and medians. Execution authenticity remains UNKNOWN without independently trusted execution evidence. Replay an archived report with the matching measured source revision.

Both end-to-end medians include request construction, execution, result verification and the independent final certificate. JSON report serialization and disk I/O are outside both timers. The R31 measurement also collects its per-call receipt digests within the client workflow. The single-worker report computes its enclosing receipt digest after the timed call. External verification time is the sum of the path's scalar or transcript rechecks and final certificate. Per-workflow sequential RSS is the largest single-child high-water RSS across the four fresh processes. Single-worker RSS is that process's high-water RSS. These are process measurements, not estimates of arithmetic storage.

The private receipt breaks worker wall time into launch through verified readiness, verified readiness through the end of the terminal exchange, and process-group reap plus pipe closure. The middle interval includes IPC and scheduling. The historical separate-call receipt supplies whole worker wall time and CPU/RSS for each child. Kernel enforcement applies from launch to completion, while the worker has no access to request operands before verified readiness. Numerical approximation, physical consistency, and empirical checks are NOT_APPLICABLE to the dimensionless exact fixtures. This fixed-form measurement grants no general workflow, production, Windows or untrusted-input admission.

[Scalar trial implementation](../asc/dev_scalar_chain.py) · [Native and falsification tests](../tests/test_scalar_chain_trial.py) · [R31 baseline and independent checks](RESEARCH_REUSE_BENCHMARK.md)
