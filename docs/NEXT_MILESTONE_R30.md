# R30 — Verified repository/documentation reconciliation and optimized next action

**Checkpoint:** ASC-CP-20261208-R30 · ASC-CONSTRUCT-001 / ASC-WP-006A · documentation and evidence review only.

## Verified R29 baseline

- [PR #31](https://github.com/drop0ne/atticus-scientific-computing/pull/31): final submitted head `6aafc07e606d5ba2eb1db2c3a7e1218d56135824`, merged main `b05df3206a3c4a2523721015a898aab3b1d0a419`, tree `ae3c97bf4d74785ff396aa764421e624bcfe55b5`.
- Final submitted-head foundation and symbolic workflows passed (48070889642, 48070889857). Preserve the first structured GCD timeout (job 147493134066) and same-revision successful retry (147494485774); the underlying timing cause remains unknown.
- All five merged jobs passed: [foundation and dedicated Windows](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48071616908), [locked symbolic](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48071616673). Linux 459 discovered, 23 skipped; Windows 459 discovered, 19 skipped. The independent reviewer read actual native log results, not a new native rerun or security certification.
- [R29 machine record](https://drive.google.com/open?id=1zdjDfUNe2t9kYUl2AOsi9g5vlPSqYA-t): 88,998 downloaded bytes, SHA-256 `e9e7eaf4aa9463b720587e7a154117a569504780bf5b9977ac8a36bab6983891`. [R29 development report](https://drive.google.com/open?id=19uhUKaWpUNRQR1iOm6saY42F7taO3Wji): 11,035 bytes, SHA-256 `3fba9843ebf13553724805aaf3f52e25df7760c293fe5de12201ce1bdbe5f274`. Both hashes independently recomputed and matched Drive metadata; the report hash matches the machine record and the R28 predecessor hash matches the Drive record. Original evidence is retained.
- The merged dedicated Windows job 147495649377 recorded eight arithmetic cases with 37 filesystem/handle/environment passes each, four required localhost cells and two supplemental mapped-loopback passes per case, six required routed cells NOT_RUN, and eight lifecycle checks passed. The arithmetic summary is PASS for its hosted gate with full network HOLD and candidate admission HOLD. Output remains withheld. No native receipt is altered by this review.

## Optimized next action — ASC-WP-006A-PEER-EVIDENCE

Do not redesign the worker merely to replace unavailable physical measurements. Treat the remaining issue as a specific lab prerequisite and admission gate, not a general programming failure.

1. Resolve current Git and read the [candidate tracker](WINDOWS_DEFAULT_DENY_PROFILE.md) and [existing peer lab procedure](WINDOWS_DEFAULT_DENY_PEER_LAB.md). Establish whether an authorized disposable offline Hyper-V host and guest exist and whether their exact Windows/runtime configuration represents the intended deployment. R30 has not established availability of this lab. Do not change personal machines, provision paid resources, connect external networks or relax the fixture requirements without separate authorization.
2. If the two-system preflight is verified, execute the existing strict isolated-peer measurements, retaining all required checks and performing the independently prepared repeat. Bind the six routed cells (IPv4, IPv6 and IPv4-mapped TCP/UDP) to native evidence on the actual worker, preserve exact original receipt bytes, and independently replay the results with the trusted producer revision. Reconcile the outcome with the complete ten-required-cell matrix, filesystem/lifecycle gates and build coverage. An unexecuted or inconclusive required cell is not a pass.
3. Present a separate named developer-profile admission decision for that exact verified scope. The seven reviewed scalar values, general Windows dispatch, public/untrusted execution and production must remain distinct. Do not expand the claimed profile or approve it merely because hosted CI is green. Preserve the existing candidate refusal until the applicable gate and maintainer decision are both satisfied.

## Productive independent work if the lab is unavailable

Continue only separately authorized work that does not require Windows admission. The preferred bounded slice under ASC-WP-005A is an end-to-end scientific verification/reuse benchmark using the existing ASC-LOCAL-1 trusted Linux interface. Select a few public or synthetic representative tasks: a polynomial derivative/normalized integral round trip, a complete affine linear-system solution and an exact arithmetic/verification chain. Use existing discovery, request and result APIs; retain exact request/receipt hashes, independent expected answers, observed computation and verification time, setup cost and failure behavior. Compare a documented baseline against reuse with transparent measurement boundaries; do not invent token savings or infer mathematical correctness from timing. Identify the next missing mathematical capabilities from actual workload evidence. Any private manuscript mapping requires separate restricted authorization; no private data or locators enter the public archive.

Existing ASC-WP-008A/009A **production** dependencies remain blocked. The 19 local developer operations are implemented, not production registered. Do not treat this review as a change to execution, dependency, data or release policy.

## Definition of done for the documentation pass

Update README, live resumption, the profile and original design tracker, reproducibility guide, developer log, changelog and machine state. Keep historical revisions, failure evidence and public archive lineage intact. Verify the documentation PR at its actual head and merged revision with all required CI and scope checks. Preserve the original R29 archive, then append an R30 checkpoint with actual results. Do not infer new measurements from this work.
