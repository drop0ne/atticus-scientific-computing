# Sequential conditional-law provenance

**ASC-WP-20261210-R42-A01 · Proposed contract for Manager review**
Finding REV-R40-003 is open. This registration authorizes research artifacts only. R41 is the accepted scientific baseline at `9b172a7b746fb6e2cc02eb4d0c25132b4ed6d6a1`. The finding dispositions, runtime fingerprint and original evidence references are in [the accepted record](../../state/r41_acceptance.json).

## Decision requested

Adopt a separate provenance record for the trusted synthetic three-coordinate Gaussian and Student-t fixtures. Restrict a chain to one scalar observation on a 3-D parent and one further scalar observation on the resulting 2-D child. A 1-D child is terminal. The direct two-observation calculation is an independent research oracle. The existing v1 descriptors, indexed and named conditioning APIs, solver admission gates and historical replay contracts retain their R41 definitions.

The current [named conditioning operation](../../asc/elliptical.py) reconstructs the child and records its last observation and parent degrees of freedom. The old observation disappears on the next call. Even a complete child descriptor cannot identify its unique parent.

For example, the Gaussian in G-DYADIC has zero center and unit Y variance. Observe Y = 1. The X shift is 1/2 and its residual variance is 3/4. Set the parent Y center to −1, Y variance to 4 and XY scatter to 1 instead. The same observation gives a shift of (1/4) × 2 and variance 1 − 1/4. The other retained parameters agree, including XZ scatter, so observing Z = −1 yields the same second descriptor too. Both input matrices are positive definite. Their Y-eliminated XZ blocks are identical and positive definite. Case P09 therefore requires distinct root and history bindings even when comparing every legacy child byte succeeds.

## Scope and acceptance predicates

| Question | Required evidence |
| --- | --- |
| Which named distribution is represented? | Canonical named parameters, units, family, df and scatter in the mathematical law projection. This projection is invariant to a consistent coordinate permutation. |
| Where did it originate? | The independently registered root law and complete ordered descriptor. Each step links its immediate predecessor, exact observed word and preceding history digest. |
| Did the operation follow the approved path? | Source and runtime receipts, the ordered schedule, independent transition calculations, verified prefix and detached whole-record digest. An unanchored digest proves no origin. |
| Do direct and sequential calculations agree? | Exact rational identity on the source inputs. Use both observation orders. Compare each stored finite path against its own stepwise projections and recorded signed deviation from the direct target. |
| Can the historical study be replayed? | The original R40 data and verifier, separately executed active verifier, unchanged exact comparisons and R41 process fingerprint. The registered accuracy control remains independent. Platform equivalence is deferred. |

For G-ROUND and T-ROUND, reversing the observations changes the stored X location by one ULP. The Student scatter also differs by one ULP. An equality requirement between those stored paths would reject legitimate rounding. An allowance of one ULP would admit some corruptions. The proposal registers each exact expected word per path. It derives no tolerance from R41 measurements.

## Registration and verification

- [Derivations](DERIVATIONS.md) specify the joint reference, scalar recursion, Student update and finite representation rules. [Fixtures](fixtures.json) hold 14 inputs, 48 expanded paths, 42 predicted successes and six expected refusals.
- [Provenance specification](PROVENANCE.md), [proposed sidecar schema](provenance.schema.json) and [four static examples](examples.json) define encodings, identities, prefix restoration and detached verification. Structural validation alone is insufficient.
- [Acceptance matrix](test_matrix.json) defines 27 proposed tests and their variants. Each failed variant needs its input and anchor identities, target guard, first observed discrepancy and exact execution source. Preserve attempts and require the designated diagnostic. Missing evidence means HOLD.
- [Registration manifest](registration.json) binds the research files and R41 dependencies. Anchor that manifest to the separate Git registration revision supplied in the handoff. The manifest excludes its own digest and future implementation identities.

From the repository root, `python -I -B research/r42_a01/reference.py --check` compares the fixed generated references to the registered bytes. It uses standard-library rational arithmetic and binary64 conversion. Runtime is bounded by the fixed fixture list and two small solves per path. A mismatch stops the check. The known-answer sidecars are design vectors. A01 grants no captured-producer identity or downstream dispatch.

## Risks and open decisions

1. A history chain can be forged in its entirety if its author controls both the data and the trusted anchor. Decide who retains the independent root, schedule and receipt anchors. Require a separate receipt for every resumable prefix.
2. The proposed descriptor digest uses canonical CPython v1 JSON. Mathematical projection normalizes signed zero while serialized evidence preserves its sign. Confirm that portable consumers will use those exact rules. Additional encodings and unit conversions require separate review.
3. Review the proposed 16 KiB and depth-eight wire limits and the single-source, single-runtime restriction. A writer upgrade or interpreter change between steps requires explicit migration evidence. Legacy children without original parents remain readable with ancestry marked unverified.

## Implementation plan after authorization

1. Freeze the reviewed version, test vectors, expected refusals, source closure and producer approval rules. Issue a separate bounded implementation packet. Keep the proposal and all predecessor hashes immutable.
2. Add the optional external record and strict decoder in a developer-only path. Commit the child, ordered history and detached receipt together. Preserve the last fully verified prefix if the append fails. Permit an identical verified retry. Reject a conflicting extension of the same registered observation schedule.
3. Independently reconstruct both steps from the original root and verify the expected words, links, detached bindings and refusal predicates. Exercise malformed, swapped, self-rehashed and incomplete chains in fresh processes, then run all historical compatibility and R41 runtime gates.
4. Submit exact-source evidence for independent review. Implementation, merge, closure and admission remain separate decisions.

The historical readiness cause remains UNKNOWN. Keep the original 3,000 ms deadline, all cancellation and cleanup assertions, and every standing hold in the accepted R41 record.
