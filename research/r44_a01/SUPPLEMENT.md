# R44-A01 independent conditioning registration

Prospective amendment to R44-L for developer qualification D and isolated research F. R44-L-REF-ORDER-01 remains open through independent acceptance. This text precedes the corrected validator. No predictions are supplied to the candidate.

## Order

1. Require bytes and size at most 16,384. Examine the detached source identity, then the authorized request digest, before JSON. Failure labels are TYPE, SIZE, SOURCE_PIN and REQUEST_PIN in that order.
2. Preserve canonical R44-L wire framing. Scan ASCII, bracket structure, nesting up to eight, at most 128 containers and at most nine entries per array or 16 per object. Require valid JSON, unique fields, bounded number tokens and byte-for-byte canonical reencoding. Reject a prior physical, trust or encoding fault before mathematical checks. Illustrations below include fixed raw framing tests, not a new JSON reference implementation.
3. Check top and parent field sets and schema, then dimensions, parent coordinate identities, units, family, degrees of freedom, matrix and vector shape, observation count. Preserve the DF precedence rule using actual observation count in 2–4 on the large route and two otherwise. Require locations and scatter to have the parent shape. Old ASC-BLOCK-REQUEST-1 inputs in this comparison route have n in {3,4} and k=2 only. For ASC-LARGE-REQUEST-1, D permits (5,2), (5,3), (6,2), (6,3). Only isolated F adds (7,3), (7,4), (8,4). No inference to the accepted R43 API or any other shapes.
4. Across the entire observation list require exact dictionaries with exactly coordinate and value (SCHEMA), then all coordinates strings (SCHEMA), then all values strings (WORD). Only then test OBSERVATION_DUPLICATE before OBSERVATION_UNKNOWN by exact parent-name membership. Never treat an ill-typed coordinate as an unknown name.
5. Validate location, row-major scatter and observation words in order, each as 16 lowercase hex digits (WORD), then finite (NONFINITE). Thus a wrong value type is a structural defect while a malformed or infinite word in a string follows coordinate association. Next check exact symmetry, observed and full strict positive definiteness in order. No approximate tests.
6. Preserve exact unrounded block and sequential identities. Evaluate representability of parent covariance when defined, terminal location, Schur, scatter, stored and ideal one-round covariances. Use nearest-even binary64, preserving input zero signs and positive computed exact zero. Reject overflow, nonzero loss to zero or loss of strict matrix positivity where required. Stored covariance when defined uses rounded scatter multiplied by the rounded df factor and rounded once more. A stored sequential refusal does not invalidate a valid direct terminal. Require every solved column to have exact zero residual. Allow no numeric substitution or partial successful output on refusal. Preserve source and request TRUST, resource limits RESOURCE, UNREPRESENTABLE as REPRESENTABILITY and ordinary DOMAIN labels.

## Independent controls in fixed order

Use a five-coordinate dimensionless Student parent with zero location, identity scatter, two degrees of freedom and names A through E. Default observation values are finite encodings of the integers one through k. Z and Q are absent. The following observations and changes register the first failure. Supplementary held-out laws are sealed independently before the prospective reference is run.

| ID | Controls | First guard |
|---|---|---|
| 01 | Z Z | OBSERVATION_DUPLICATE |
| 02 | Z E Z | OBSERVATION_DUPLICATE |
| 03 | D D Z | OBSERVATION_DUPLICATE |
| 04 | D E E and infinite final word | OBSERVATION_DUPLICATE |
| 05 | Z D and malformed first word | OBSERVATION_UNKNOWN |
| 06 | D Z Q and NaN final word | OBSERVATION_UNKNOWN |
| 07 | D D D D | OBSERVATION_COUNT |
| 08 | Z Q Z Q | OBSERVATION_COUNT |
| 09 | Z Z Z Z and malformed last item | OBSERVATION_COUNT |
| 10 | null null | SCHEMA |
| 11 | D D and integer coordinate | SCHEMA |
| 12 | Z Z and list coordinate | SCHEMA |
| 13 | Z and boolean with null value | SCHEMA |
| 14 | two equal dictionary coordinates | SCHEMA |
| 15 | Z Z and missing final value | SCHEMA |
| 16 | D D and extra field | SCHEMA |
| 17 | Z Z and integer value | WORD |
| 18 | D D and null value | WORD |
| 19 | Z D Q and array value | WORD |
| 20 | Z Z and malformed string value | OBSERVATION_DUPLICATE |
| 21 | E E and malformed location string | OBSERVATION_DUPLICATE |
| 22 | Z D and asymmetric scatter | OBSERVATION_UNKNOWN |
| 23 | D E with malformed word then infinity | WORD |
| 24 | E D with NaN then malformed word | NONFINITE |
| 25 | Z Z with unknown units and noncanonical final LF | CANONICAL |
| 26 | Z Z with duplicate top key and invalid family | DUPLICATE_KEY |
| 27 | Z Z with oversized array and invalid units | ARRAY_LIMIT |
| 28 | Z Z with excessive nesting and invalid family | DEPTH |
| 29 | Z Z with invalid units, LF and wrong request pin | REQUEST_PIN |
| 30 | Z Z with invalid family, LF and wrong source and request pins | SOURCE_PIN |
| 31 | Z Z with malformed word, overlong bytes and wrong source and request pins | SIZE |
| 32 | Z Z with invalid units, duplicate key and wrong source pin | SOURCE_PIN |

## Frozen inventory

D has 424 original phase-one requests, 32 new held-out requests (four per permitted shape and family pair) and the 32 faults in order. F uses these same 488 followed by 192 phase-two requests under a single isolated revision. Retain the two bounded batches and a 900 s campaign limit, 512 MiB address space and 5 s per isolated case. Preserve the 65,536-bit and 65,536-work guards and separate 512 KiB diagnostic limit. Preserve both originals of the ten cross-phase byte overlaps under distinct external ordinal identities. For the identical 8D, k=3 X30 control the dimension guard wins under D and the count guard under F, matching the respective historical domains. F applies the expanded domain to both visits of that one frame. No mathematical target or historical file changes. Every raw request, expected label and exact output is digest-bound before trial. All controls and labels remain outside the candidate process. Freeze each campaign before offline comparison.
