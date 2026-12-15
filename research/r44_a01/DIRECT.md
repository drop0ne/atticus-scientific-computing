# R44-A01 developer registration • exact simultaneous conditioning

## Scope and chronology

This registration covers one trusted synthetic developer call, its mathematical comparison and detached restoration. Preliminary code is being drafted in parallel from the two pre-existing research revisions. No new candidate runs until the corrected independent reference, immutable requests, exact predictions and controls are registered. No revisions to R43 source, descriptors, events or historical evidence. No persistent chain, continuation, dispatch, new dependency, producer admission or production claim.

The comparison campaign uses 232 ASC-BLOCK-REQUEST-1 requests under their original dimension limits and the independently pinned ASC-LARGE-REQUEST-1 inventory. Only the latter, restricted to five or six coordinates and two or three observations, forms the new implementation domain. It leaves two to four coordinates. There is no one-coordinate remainder for these four shapes. The bare request schema, exact field sets, guard priority including structural checks on **all** observations, data-word convention and supplemental combined faults follow the independent guard registration. A repeated unknown name reaches OBSERVATION_DUPLICATE only after authorization, framing, count, structure and types pass. Comparison-route outputs in this study use a fresh event and preserve the registered old scientific projection. The accepted R43 route retains its own scanner, descriptors and source-bound history.

## Wire and arithmetic

The wire is sorted, compact JSON with ASCII escaping and no whitespace or trailing newline. Require exact bytes, size at most 16,384 before hashing, lowercase 64-hex source and request pins in that order, ASCII framing, at most eight nested containers including the root, 128 containers in total, nine entries per array and 16 fields per object. Limit integer tokens to four digits excluding sign and decimal or exponent tokens to eight characters. Reject duplicate keys, nonfinite numbers and any mismatch on canonical re-encoding. Apply the limits to request, terminal, event and each detached plan and receipt separately. Exact diagnostics have their own 524,288-byte ceiling.

An input consists of schema, parent and observations. Parent fields are coordinates, units, family, df, location and scatter. Names are unique ASCII identifiers up to 32 characters beginning with a letter or underscore. Units are "1". GAUSSIAN has null df. STUDENT_T has strict integer df in 1 through 1000 minus the observed count. For guard precedence use actual count in 2 through 4 on the larger route and two otherwise. Each observation pairs coordinate and value. Numerical components are 16 lowercase hex digits encoding finite binary64 values. Preserve signed input words. Require exact symmetry and strict positive definiteness, observed block before complete parent. Require representability and strict positivity of the rounded parent covariance when it exists. A Student parent with one or two degrees of freedom has no covariance.

[Resource proof](BOUNDS.md) fixes the scaling and direct formulas. Require exact divisions and verify every solved column against the original system. Preserve exact rational diagnostics, direct binary64 words and the separate one-round covariance. Round location, Schur complement and scatter separately from their exact rational values, with nearest-even rounding and positive computed exact zero. Check rounded Schur and scatter positivity. Form stored covariance from rounded scatter with a separately rounded degrees-of-freedom factor, preserving stored zero signs, then check its positivity. Check range of one-round ideal covariance separately. No disappearance of nonzeros, overflow, jitter, approximate gate or fallback. Compare stored sequential paths separately. An intermediate failure on such a path does not veto the direct calculation.

Require ASC-LARGE-DIAGNOSTIC-1 with direct exact fields, solves, delta, words, exact_covariance_one_round, residuals and meter. Rational pairs are reduced hex strings with positive denominator. Residuals must be exactly zero on every right-hand side. Additionally preserve the condition and rounded residual diagnostics on the R43 comparison route. The independent reviewer must establish the mathematical projection without calling these components. Every registered guard and category must match exactly. Wire resource limits or metered exhaustion return REFUSED with category RESOURCE and no terminal. Unexpected invariant or execution failure blocks qualification. Do not accept partial output after supervisor timeout or memory exhaustion.

## Detached event and reviewer protocol

Let H be SHA-256 over canonical ASCII JSON, represented in lowercase hex. The controller externally fixes the authorized request digest and the measured source-manifest digest. The manifest binds revision, tree, executable source closure, command, request inventory and runtime. A proposal cannot authorize itself.

- Terminal is exactly schema ASC-LARGE-TERMINAL-1 and words, the stored fields coordinates, df, location, schur, scatter and covariance in retained parent order.
- Event fields are schema ASC-LARGE-EVENT-2, source (manifest digest), root (H of immediate and original parent), request (H of request), terminal (H of terminal), observations (exact ordered input), observation_set_id, law and history.
- For observation_set_id hash the pair of tag ASC-LARGE-OBS-SET-2 and observations sorted by name with signed zero mapped to positive zero. The original input sign remains in the ordered history.
- For law hash the list consisting of ASC-LARGE-LAW-1, family, terminal df, sorted names, exact location and exact scatter aligned on those names on both axes. For history hash the pair of ASC-LARGE-DIRECT-2 and the complete event before adding history.
- The independent pre-execution plan for a success contains index (integer 0 through 511), request, authorized (both the request digest), source, runtime (runtime digest) and alter_source (false). An event has one terminal and no continuation.
- Freeze observations before independent review. For an accepted comparison the external reviewer supplies schema ASC-LARGE-RECEIPT-2 with plan, launch, source, compare, row, history, event and terminal. These are digests of the plan, invocation witness, source manifest, individual comparison, complete proposal, ordered history, event and terminal respectively. The reviewer independently establishes those relationships and holds a separately authenticated register digest. The expected head for one restoration is H of its registered receipt. A producer does not issue a head or receipt.
- In a fresh process authenticate the register and case independently, then verify the supplied plan and receipt bytes, expected head, request, terminal and event. Validate every shape and binding. The reviewer's exact-law digest is anchored by the event. Restoration returns the decoded terminal only. Existing evidence does not authenticate a new call. Control of both the external anchors and the proposed evidence defeats this trust boundary.

Require every successful terminal to restore. For controls, reject missing anchors (ANCHOR), stale or substituted receipt under an unchanged head (HEAD), a different plan (PLAN), substituted request (REQUEST_PIN), terminal (TERMINAL) or event (EVENT). Also require independent rejection of changed launch, source, response or trusted-register binding and distinguish distinct parents with an identical terminal. Identical verified readback must succeed.

## Independent execution and unit checks

Require operating-system file denial against the actual references and a separate readable canary before loading the developer modules. No labels, predictions or answer digests enter a candidate invocation. Limit each isolated child to 512 MiB address space and five seconds wall time and the campaign to 900 seconds. Keep all observed outputs and process receipts, including failures.

Exercise a synthetic identity Gaussian and Student law analytically, observation permutation and zero signs, malformed inputs, unsupported dimensions, trust substitution, meter exhaustion, diagnostic byte boundaries, zero-loss refusal, exact divisions and original-system residual failure. Test arithmetic limits both at and just beyond 65,536 and force an early work refusal under an injected lower ceiling without changing registered settings. Such injections are controls only. Unit fixtures and anchors confer no authority over campaign cases.

### Unit controls fixed before candidate execution

Use names A onward, sorted, zero location and identity scatter, observing the last k coordinates in order unless stated otherwise. These tests are separate from the blinded mathematical inventory.

| Control | Prediction |
|---|---|
| Gaussian n=5,6 and k=2,3 with d=(1,2) or (1,2,1) | Solves [d,0], delta 5 or 6, zero residuals, retained mean zero, all retained matrices identity |
| Student n=6, k=3, ν=2 with d=(1,2,1) | df 5, scatter diagonal 8/5 (3ff999999999999a), exact covariance diagonal 8/3, one-round 4005555555555555, stored 4005555555555556 |
| Gaussian n=5, d=(1,−0), reverse order then change to positive zero | Three request and history identities, one normalized observation set, exact law and terminal |
| Repeated absent coordinate, wrong value type, wrong coordinate type, then excess observations | In turn OBSERVATION_DUPLICATE, WORD, SCHEMA, OBSERVATION_COUNT |
| Invalid pins over noncanonical bytes, excessive bytes with no pins | SOURCE_PIN before REQUEST_PIN before decoding, SIZE before either |
| Larger route n=4 or 7, comparison route n=5 | DIMENSION |
| Student n=5, k=3 with d=(1,1,1) | ν=997 yields df 1000, reject 998, bool and floating df with DF |
| Framing | Nine array elements allowed, ten trigger ARRAY_LIMIT. Reject size 16,385, depth nine, duplicate keys, non-ASCII, nonfinite tokens, malformed JSON, five-digit integers and trailing space |
| Independent identity Gaussian n=5, d=(1,2) | Exact event and terminal match independent wire construction. Restore with test anchors only, then require each of the detached guards above |
| Integer and work ceiling | Accept 65,536 bits or ticks, refuse 65,537. Diagnostic accepts 524,288 bytes, refuses one more. Work ceiling lowered to one in a scoped test double must give RESOURCE with no terminal |
| Invariants | Division of 7 by 3 and a purported solution 3 to 1x=2 raise arithmetic errors |
| Binary64 rounding | Exact zero yields positive zero. 3/2^1075 rounds to two minimum subnormals. 1+2^−53 rounds to one. Refuse ±1/2^1075 and 2^1024−2^970 |
