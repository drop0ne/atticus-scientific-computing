# Request contract prototype — v0.1

The standard-library implementation in [asc/contracts.py](../asc/contracts.py) is a non-executing prototype of the [backend contract](BACKEND_CONTRACT.md). It does not import scientific packages, register capabilities, invoke programs, or enforce an OS-level sandbox.

## Input and output

`decode_request(payload: bytes)` accepts UTF-8 JSON, exactly the envelope fields in the backend contract, up to 16 KiB. Duplicate keys, unknown fields, floating and nonfinite JSON numbers, unknown schema versions and malformed identifiers fail closed with ContractError. Exact values use typed integer strings or reduced rational numerator/positive-denominator strings, at most 128 ASCII digits per component; no leading zeros, exponent notation or implicit conversions. Up to 32 named arguments and 16 short textual assumptions. Assumptions are retained only as data; they do not execute or establish authority. Only exact precision is implemented. Resource requests must be positive integers at most 30,000 ms and 512 MiB. These are provisional input ceilings, **not enforced execution limits**.

`preview_request(payload: bytes)` validates the same input and returns UNAVAILABLE, no output, no evidence, and all four scientific checks NOT_RUN. The sample capability ID in BACKEND_CONTRACT.md remains unregistered. Invalid input raises ContractError rather than being dispatched. No arbitrary expression parsing, shell, eval or dynamic backend import.

## Verification and remaining work

Unit tests cover round-trip validation, duplicate keys, bounds, exact encoding, malformed and deeply nested inputs, unknown fields, invalid revisions and unavailable responses. CI must pass on the pinned Python runtime before acceptance. Capability-specific descriptor validation, registry discovery, general result schemas, enforced process/resource controls and scientific evidence contracts remain open. These functions are development tooling, not registered scientific capabilities.

## Candidate discovery extension
See [CAPABILITY_EVIDENCE_CONTRACT.md](CAPABILITY_EVIDENCE_CONTRACT.md) for the separate proposed-capability catalog, candidate-specific argument checks and non-executing result validator. The original `preview_request` remains unchanged. The new preview cannot dispatch or promote a proposal. General successful-result schemas and enforced execution limits remain pending.

## Result and resource extension
See [RESULT_RESOURCE_CONTRACT.md](RESULT_RESOURCE_CONTRACT.md) for the strict synthetic success-record contract and local resource ceiling planning. Existing request and non-executing preview semantics are unchanged. No actual worker is launched or certified.
