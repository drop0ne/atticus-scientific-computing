# Capability discovery and scientific evidence — v0.1 prototype

## Capability registry boundary
The active registry `state/capabilities.json` remains empty. The separate [proposal catalog](../state/capability_proposals.json) contains four design candidates: exact rational addition, multiplication and division, and integer greatest common divisor. They have stable identifiers/revisions, typed arguments, explicit domain guards, purpose, dimensionless units, exact output types, assumptions, backend profile and verification plans. They are not implemented scientific functions. `PROPOSED` and `execution_enabled=false` are invariant for this catalog.

`asc.registry.read_proposals()` loads and checks the fixed public catalog against backend-profile IDs. `discover_proposals()` returns detached metadata ordered by ID/revision. No arbitrary import, path or program selection occurs. `preview_candidate_request(payload)` decodes the existing bounded request and checks exact argument names, types and nonzero constraints for a known proposal. It returns an explicit UNAVAILABLE response for unknown ID, unknown revision or unapproved proposal. An explicit local denial produces DENIED; a non-denial does not grant authority. Invalid requests raise ContractError. `validate_preview_result` verifies identity and rejects any non-null output, nonempty evidence, claimed scientific check, inconsistent error or success. No successful-execution envelope or dispatcher is implemented.

Example discovery (from the checkout, standard library only):
```python
from asc.registry import discover_proposals
for item in discover_proposals():
    print(item["capability_id"], item["revision"], item["status"])
```

## Scientific check records
`asc.evidence.validate_check(record)` validates one data record under schema 0.1. Fields: check ID/revision, dimension, status, applicability, target, regime, assumptions, reference (source ID, edition, SHA-256), method, backend, precision, comparison, evidence identities, reason and limitations. The four dimensions remain independent. There is no aggregate truth score.

- PASS/FAIL require an applicable regime, explicit assumptions, pinned reference identity, at least one evidence identity, method, backend and precision. The current scalar comparison requires typed exact expected/observed values, nonnegative absolute tolerance and reported uncertainty, a common unit label and tolerance rationale. It checks exact arithmetic consistency under `abs(observed-expected) <= absolute_tolerance`; the equality boundary passes. Uncertainty is recorded and not silently combined with the tolerance. Actual unit compatibility, source authenticity, observation accuracy, applicability, uncertainty validity and reference independence are not verified by this validator.
- UNKNOWN and NOT_RUN keep a reason and no completed scalar comparison; NOT_APPLICABLE requires that applicability be explicitly recorded as NOT_APPLICABLE. These are not passes. Reference/method/precision may be absent when a check was not completed, with explanation.
- The code validates a record's declared structure and, where present, one scalar comparison; it does not certify that a solver ran or a physical/empirical claim is true. Digest format is not digest verification. Tests use synthetic reference/observation identifiers and expected values, not research evidence.

The scientific evidence contract is intentionally limited. Proof objects, symbolic equivalence, convergence, physical dimensional analysis, uncertainty propagation, reference datasets, general result serialization and enforced OS-level execution controls remain pending. No external data is used in these fixtures, and no dependency or capability is promoted.

## Reproduction
`python -m unittest discover -s tests -v` includes registry and evidence tests. `python tools/validate_state.py` checks proposal count, profile coverage and non-execution metadata. Both foundation and symbolic trial CI gates remain mandatory. Check actual GitHub results before acceptance.
