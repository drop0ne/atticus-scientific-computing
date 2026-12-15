# R44 • Exact simultaneous conditioning

This optional developer component accepts a **trusted synthetic** Gaussian or Student-t parent in five or six dimensions with two or three distinct named observations. Only the four registered shapes and dimensionless units are in scope. [R44 acceptance](R44_ACCEPTANCE.md) covers the specific merged event only. Leave its [interface](R43_BLOCK.md), event identities and historical paths unchanged. Authorization for this candidate grants no dispatch, persistence, external inputs or unrestricted producer status.

## One proposal

The independent controller must first verify the source manifest, runtime and registered request. It retains the plan and its detached anchors. The following fragment assumes those inputs already exist.

```python
from asc.large_event import propose

row = propose(request_bytes, measured_manifest_sha256,
              request_pin=plan["authorized"], source_pin=plan["source"])
```

Use [canonical ASCII frames](../asc/large_wire.py). ASC-LARGE-REQUEST-1 contains a parent and ordered observation list. Supply the location, full scatter and observations as lowercase binary64 hex words aligned on unique names. The [registration](../research/r44_a01/DIRECT.md) specifies guards, exact fields and examples. The older ASC-BLOCK-REQUEST-1 route here is reserved for comparison against the original small-block requests. For accepted R43 operations keep using its original implementation.

The [integer kernel](../asc/large_kernel.py) solves the innovation and all retained columns together. It checks every elimination remainder and substitutes every solved column into the original observed system. It rounds only at the specified representation boundaries. For example, conditioning a six-dimensional identity-scatter Student parent with two degrees of freedom on the last three values (1, 2, 1) gives five degrees of freedom. The exact covariance diagonal is 8/3. Rounding it once produces 4005555555555555, while the registered stored-covariance rule produces 4005555555555556. Keep both values. No tolerance or sequential storage requirement applies to the direct operation.

On OK preserve the complete proposal including the event, terminal, direct exact values, rounded words, residuals and meter. REFUSED gives a guard and category without a partial terminal. A failed invariant, missing process result or timeout blocks qualification. The [bounds](../research/r44_a01/BOUNDS.md) cover the fixed integer grid and metered work. A supervisor independently enforces the process limits. The 512 KiB diagnostic budget does not increase the 16 KiB wire limit.

## Verified readback

After observation freeze and an independent mathematical comparison, the reviewer must bind the invocation, full response, comparison and event to the detached plan. Authenticate the register independently and select its expected receipt head for this exact request. In a fresh process call [restore](../asc/large_event.py) with the canonical byte frames.

```python
from asc.large_event import restore

terminal = restore(request_bytes, terminal_bytes, event_bytes,
                   trusted_plan=plan_bytes, trusted_receipt=receipt_bytes,
                   expected_head=current_receipt_sha256)
```

A failed binding raises ValueError. Never take the expected head from the proposal. This function restores a reviewed terminal without repeating the solve. An externally trusted reviewer must independently verify the exact law and the evidence digests. A forged set of mutually consistent anchors would defeat this design if the reviewer lost control of that boundary.

For local unit checks in the approved development profile use `python -m unittest discover -s tests -p test_large_conditioning.py`. The tests use synthetic test-only anchors and are separate from isolated scientific qualification. Keep the unresolved readiness and numerical sensitivity findings open. The registered refusal-order correction is accepted within scope.
