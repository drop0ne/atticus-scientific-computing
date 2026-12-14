# R41 scientific acceptance

The Manager accepted `ASC-CP-20261210-R41` with findings on December 10, 2026 under `ASC-MGR-CP-20261210-R41-ACCEPTED`. This decision applies to [PR #45](https://github.com/drop0ne/atticus-scientific-computing/pull/45), merged at `9b172a7b746fb6e2cc02eb4d0c25132b4ed6d6a1` with tree `bbc966ec09e027dcbb4906e20bf0b06216251ff9`. The submitted and merged trees match. The two parents and all six merged job identities appear in the [acceptance record](../state/r41_acceptance.json).

## Evidence and scope

The submitted and merged events each passed six jobs. Merged Linux foundation passed 681 of 707 tests with 26 skipped. Windows passed 666 with 41 skipped. Each symbolic suite passed all 11. Linux numerical and Windows failure-audit controls passed. The two earlier numerical failures, jobs 148865339499 and 148875230864, remain part of the record. [Foundation](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48622690816) · [Symbolic](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/48622690840)

| Finding | Manager disposition and boundary |
| --- | --- |
| REV-R40-001 | CLOSED for the qualified one-observation Gaussian and Student-t domain in two or three dimensions. Both APIs returned `7.5e-201`. All 45 registered cases and 468 field checks passed. |
| REV-R40-002 | CLOSED for the independent registered mathematical verifier. All 11 mutations were detected and 149 invariant probes passed. Common inputs, binary64 and runtime dependencies remain. |
| REV-R41-001 | CLOSED for the fingerprinted reproduction runtime only. Four fresh instances on two hosts produced eight exact study matches. |
| REV-R40-003 | OPEN. Existing descriptors lack authenticated root and immediate parent identity and replace the prior conditioning metadata. Sequential provenance awaits review. |

The historical replay covers 32 original shards, 6,144 synthetic vectors, all 64 records and decisions, Philox restoration and downstream events. The qualified process fingerprint is `0006611b2ff7facb16b72ecff09ec5afc24f5fe6b8e5145f0281360a86676267`. The original R40 process fingerprint is unknown. At the registered erfc argument, historical bits end in `5f94` and the independently rounded result ends in `5f95`. Ordinary-host historical equality can fail. Platform equivalence remains deferred. [Runtime command and controls](R41_REFERENCE_REPLAY.md) · [Numerical domain](CONDITIONING_R41A02.md)

## Recovery

Verify the [accepted checkpoint](https://drive.google.com/file/d/12H1mDw2wqPTwry8vkORQNx44Z0dptNm4/view) against SHA-256 `4ecd5ae6fd07323586661565c380adad68a60617c58d48610ac47134063ab3b9`. Compare it byte for byte with `state/r41_acceptance.json`. Verify the [public qualification ZIP](https://drive.google.com/file/d/13AnF26oF9yM2tz16oxzGJDT3uOfARSsA/view) against SHA-256 `7e60b8e1a9d44580920a0041c54aa6587458d56f9ff73f8d75f36ecb0005275e` and check all 17 entries in SHA256SUMS. Its original B05 handoff reflects the earlier review stage. This later Manager decision governs status. The operator checkpoint retains the 115 merged originals and the predecessor attempts.

All standing holds in the machine record apply. The historical readiness cause remains UNKNOWN. Preserve the 3,000 ms exact-worker deadline and cleanup checks. [Previous R40 guides and manifest](https://drive.google.com/file/d/1Kgx_84cLzugcMLQ14ZtOpM5lzyk5pHPb/view)
