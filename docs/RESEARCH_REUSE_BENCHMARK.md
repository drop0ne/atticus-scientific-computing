# Exact research workflows through ASC-LOCAL-1

R33 extends the six R31 synthetic workflows with three cases. It compares both revisions of the general linear solver on identical inputs and evaluates a definite integral at the polynomial degree limit. The benchmark uses the supervised Linux x86-64 developer profile with pinned standard-GIL CPython 3.14.10. The original R31 report and its measured sources have separate replay instructions below.

## Revision 2 comparisons

| Case | Result to check | Independent calculation |
| --- | --- | --- |
| Consistent system | Solve the R31 affine fixture at revisions 1 and 2. Both return the same particular solution, basis, free columns and ranks. Revision 2 adds `inconsistency_witness: null`. | Verify every residual, the nonzero minor and both independent free coordinates. A non-null witness fails. |
| Inconsistent system | On the changed right-hand side (5, −1, 10), both revisions return INCONSISTENT with ranks 2 and 3. Revision 2 also returns the three-by-one rational column y = (−2, −1, 1). | Multiply the returned y into all four columns of A to check yᵀA = 0, then check yᵀb = 1. The independent baseline constructs y from a cross product of two columns of A and scales it by its dot product with b. On this fixture the left nullspace is one-dimensional, so this normalization determines y uniquely. |
| Degree-32 definite integral | `math.polynomial.integrate_definite` revision 1 returns the reduced rational 1/33 for x³² on [0, 1]. The existing polynomial-valued integration control returns `OUTPUT_LIMIT_EXCEEDED`. | A scalar z must satisfy 33z = 1. A separate exact calculation substitutes t = 1 − x and sums the 33 integrated binomial terms of (1 − t)³². |

The revision-2 report records every advertised capability revision. The replay reconstructs each original request with its explicit revision, then checks the measured worker limits, sources, exact output and error disposition. The summary compares the common solver fields and both degree-32 outcomes directly. Its counts distinguish unique operation IDs from unique (ID, revision) pairs.

The local Debian 13 x86-64 run used commit `3392d457d23c7a27381619d92cb5e0dc61245687` and pinned CPython 3.14.10. In three repetitions the 27 workflow samples matched all 27 fixed expectations and all 27 in-process baselines. The 42 supervised requests exercised eight operation IDs and nine (ID, revision) pairs. The worker returned 36 exact successes, three expected degree-limit errors and three expected divide-by-zero errors. All six common-field comparisons across the two solver fixtures and three repetitions matched. Every inconsistent revision-2 result included the normalized three-entry witness. Every definite-integral result was 1/33. [Original local report](../evidence/research_reuse_002/local.json)

| Compared outcome | Median end-to-end workflow (ms) | Median independent final check (ms) |
| --- | ---: | ---: |
| Affine system, revision 1 | 87.978 | 0.101 |
| Affine system, revision 2 | 85.645 | 0.098 |
| Inconsistent system, revision 1 | 81.744 | 0.010 |
| Inconsistent system, revision 2 | 98.861 | 0.054 |
| Degree-32 polynomial-valued integral, expected rejection | 86.955 | 0.001 |
| Degree-32 scalar definite integral | 82.705 | 0.027 |

Each median uses three observations. End-to-end times include one supervised worker launch and SDK recheck in each displayed case. The final certificate check is measured separately. SDK import took 20.306 ms and catalog discovery took 0.960 ms. These timings describe this host and run.

The retained report is 233,083 bytes with SHA-256 `d9e178b87ec2f6005a79a689cf730dece78796f639e1c446d5eb1d16184d21de`, including its final LF. Its original worker and verifier source digests are bound to the producer commit. To replay those bytes from a later checkout, use a new worktree at that producer. The report itself was committed after the measurement and is read from the current checkout.

```sh
report="$(pwd)/evidence/research_reuse_002/local.json"
producer=3392d457d23c7a27381619d92cb5e0dc61245687
git worktree add --detach /tmp/asc-r33-reuse-producer "$producer"
(
    cd /tmp/asc-r33-reuse-producer || exit 1
    python tools/verify_research_reuse.py "$report" --revision "$producer"
    python tools/summarize_research_reuse.py "$report" --revision "$producer"
)
```

From a clean checkout run the commands below with a new output filename. The live measurement requires the pinned Linux runtime. The offline checker replays the exact source-bound requests without starting workers.

```sh
python tools/run_research_reuse.py --repeats 3 --output /tmp/asc-r33-reuse.json
python tools/verify_research_reuse.py /tmp/asc-r33-reuse.json --revision "$(git rev-parse HEAD)"
python tools/summarize_research_reuse.py /tmp/asc-r33-reuse.json --revision "$(git rev-parse HEAD)"
```

The Linux foundation job emits the complete report in numbered `ASC_REUSE_PART` fragments with its byte length and SHA-256. Join the fragments in index order and append one LF before checking the digest. Per-host timings and resident memory are observations of these synthetic cases. Offline mathematical verification does not attest to the execution environment. Physical, empirical and numerical approximation checks are outside the scope of this exact benchmark.

## R31 measured baseline

At R31, ASC-WP-005A used three synthetic research workflows and three controls to measure what a local developer can compute, verify and reuse with the existing 19-operation catalog. The benchmark calls the supervised Linux x86-64 SDK with pinned standard-GIL CPython 3.14.10. No additional scientific backend or reference dataset is required. The Windows peer lab remains an external prerequisite for a different packet. [Lab availability record](../evidence/research_reuse_001/peer_availability.json)

### R31 mathematical results

All inputs are exact and dimensionless. Polynomial coefficients are in ascending order in ℚ[x]. Matrix column indices start at zero. Each dependent request consumes the actual preceding result. Each successful step is verified from its original request bytes, then the completed workflow is compared with a hand-derived answer and a separate standard-library calculation.

| Workflow | Expected result and independent check |
| --- | --- |
| Polynomial round trip | Differentiate P = 7/3 − 2x/5 + 5x³/4 − 3x⁴/7, then integrate with F(0) = 0. The result is P − 7/3. Five distinct exact evaluations and the degree-four bound determine the polynomial. A nonzero recovered constant fails. |
| Complete affine system | For A with rows (2,−1,0,3), (0,0,3,−2), (4,−2,3,4) and b = (5,−1,9), the solutions are (5/2,0,−1/3,0) + s(1/2,1,0,0) + t(−3/2,0,2/3,1), for rational s,t. A nonzero minor and the row dependency give rank two. Residuals and the independent unit coordinates in columns 1 and 3 prove the basis spans the nullspace. The baseline uses rational elimination for rank and Cramer's rule for the pivot coordinates. |
| Scalar chain | Compute gcd(−84,30) = 6, multiply by −7/15, add 11/6, then divide by −29/14. The result is 7/15. An independent integer identity checks the final value. |
| Degree ceiling | Integrating x³² with zero constant would require coefficient 1/33 at degree 33. The bounded polynomial operation returns OUTPUT_LIMIT_EXCEEDED with no output. |
| Inconsistent system | Change only the last component of b to 10. The third row of A equals twice the first plus the second, while 10 ≠ 2(5) − 1. The solver returns a successful INCONSISTENT classification, rank 2 and augmented rank 3. |
| Zero divisor | Add −5/7 and 5/7, then pass the computed zero into a division. The division returns INVALID_OPERATION with no output. |

The local run produced 18 workflow samples in three repetitions. All 27 successful worker outputs passed SDK verification. All six expected error receipts matched the worker's input digest and preserved their specific codes. Their output-level mathematical checks are NOT_RUN. The verifier also checks that every expected step occurred and that a measured receipt was never substituted for a second execution. Physical consistency, numerical approximation and empirical confirmation are NOT_APPLICABLE for the fixtures. Execution authenticity remains UNKNOWN on offline replay. [R31 fixture definitions and oracles](https://github.com/drop0ne/atticus-scientific-computing/blob/b9bda3721f46aa9369cbb56aaf0204aa1b805c62/tools/research_reuse_cases.py) · [Original local report](../evidence/research_reuse_001/local.json)

### R31 execution and verification costs

Local medians in milliseconds, n = 3 per workflow. Each SDK execute call launches one constrained worker and includes control setup, computation, the supervisor's checks and teardown. SDK recheck measures a separate offline verify_result call per step. Final check measures the workflow-specific certificate. The in-process baseline constructs the same result or detects the same domain boundary with Python integers, math.gcd and fractions.Fraction. It uses the fixed synthetic cases, omits the worker and receipt machinery, and excludes final comparison. These timings compare the cost of obtaining the answers through the two paths. They do not estimate algorithm-only speed, engineering hours or model tokens.

| Workflow | Calls per repetition | Direct baseline | SDK execute, summed | SDK recheck, summed | Final check | End-to-end ASC workflow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Polynomial round trip | 2 | 0.050 | 208.628 | 0.180 | 0.151 | 209.049 |
| Complete affine system | 1 | 0.066 | 105.331 | 0.630 | 0.094 | 106.123 |
| Scalar chain | 4 | 0.008 | 371.069 | 0.267 | 0.026 | 371.761 |
| Degree ceiling | 1 | 0.005 | 94.009 | 0.259 | 0.002 | 94.405 |
| Inconsistent system | 1 | 0.060 | 94.937 | 0.432 | 0.010 | 95.538 |
| Zero divisor | 2 | 0.011 | 186.789 | 0.129 | 0.001 | 187.117 |

Setup in a fresh driver process took 18.717 ms for the SDK import and 0.960 ms for discovery. The largest measured worker peak RSS was 21,008,384 bytes. Timing uses a monotonic clock. End-to-end covers input construction, serialization, execution, SDK rechecks and collecting step evidence. It excludes baseline execution, final workflow verification, report serialization and disk I/O. Each column is independently aggregated. No warm worker or batch mode was used. Three sequential observations on one host give a local cost comparison; repeat on the deployment host for a performance decision.

### R31 reuse and capability priorities

The six workflows used seven distinct catalog operations in 33 actual worker invocations. Integration was reused for a valid round trip and its degree boundary. The same general solver classified both systems, and the same add and divide operations served the scalar chain and zero-divisor control. Clients supplied only typed arguments and chaining logic. All 33 calls reused the existing OS controls, request binding, typed receipts and result-verification API. The comparison baseline and independent certificates live in the benchmark only.

1. **Expose an exact inconsistency witness.** The solver already answers consistency and rank. To certify the inconsistent example independently, the caller supplies y = (−2,−1,1) and checks yᵀA = 0 and yᵀb = 1. A solver result carrying such a witness would give consumers a short, checkable certificate without reconstructing the row dependence. Existing transpose and homogeneous-solve operations can help construct candidates. A follow-up should test witness correctness and absence on consistent systems.
2. **Evaluate a bounded definite polynomial integral with scalar output.** The degree-32 control demonstrates an output representation boundary. On the same input, the definite integral over [0,1] would be 1/33 and fits the scalar contract. This is a proposed extension; its performance and demand beyond this fixture are unmeasured. Keep the degree-32 output ceiling for polynomial-valued antiderivatives.

The three positive workflows needed no new primitive. The four-call scalar chain had the highest execution cost. This supports evaluating the engineering cost of supervised composition separately from adding mathematical operations. No change to isolation or the production and untrusted-execution holds follows from these measurements.

### Replay the archived R31 report

The R31 merged checkout contains its original report, source-bound verifier and summarizer. The R33 verifier requires revision-2 reports. Check out the pinned R31 tree in a new directory using the commands below. In a shallow checkout, first fetch the identified R31 merge from the project repository. The local report was produced on revision `194047bfb2f5177aa0bedb447b98524f4f0f9821`. Its 163,004 original bytes, including the final LF, have SHA-256 `0585c8845b0f1cdedd93374780b8a0d85f385e65e6b2620bb0fb35f521bd36b0`. Each request is stored as its exact ASCII string. Each receipt hash covers compact, sorted, ASCII JSON bytes without a trailing newline.

```sh
git worktree add --detach /tmp/asc-reuse-r31 b9bda3721f46aa9369cbb56aaf0204aa1b805c62
cd /tmp/asc-reuse-r31
python tools/verify_research_reuse.py evidence/research_reuse_001/local.json --revision 194047bfb2f5177aa0bedb447b98524f4f0f9821
python tools/summarize_research_reuse.py evidence/research_reuse_001/local.json
python tools/run_research_reuse.py --repeats 3 --output /tmp/asc-reuse-fresh.json
python tools/verify_research_reuse.py /tmp/asc-reuse-fresh.json --revision "$(git rev-parse HEAD)"
```

Use a fresh output filename for each run. The driver accepts one to five repeats and records unsuccessful worker receipts. A failed scientific or control check gives the command a nonzero exit status. The verifier requires the measured source digests, reproduces exact requests from the previous verified outputs and checks every error disposition and workflow certificate. A changed output, dropped basis vector, substituted digest or duplicated receipt fails replay. Reported timings and process identities are observations whose internal consistency can be checked offline.

The Linux foundation job repeats the entire measurement and offline replay on a separate runner. Its log contains numbered `ASC_REUSE_PART` lines followed by the complete report's byte length and SHA-256. To recover the original file, remove the CI timestamp and the marker and index from each line, concatenate the JSON fragments in index order, append one LF, and verify the resulting digest. Final CI identities and checkpoint links appear in the R31 public archive. [Archived measurement driver](https://github.com/drop0ne/atticus-scientific-computing/blob/b9bda3721f46aa9369cbb56aaf0204aa1b805c62/tools/run_research_reuse.py) · [Archived verifier](https://github.com/drop0ne/atticus-scientific-computing/blob/b9bda3721f46aa9369cbb56aaf0204aa1b805c62/tools/verify_research_reuse.py) · [Resumption](../RESUME.md)
