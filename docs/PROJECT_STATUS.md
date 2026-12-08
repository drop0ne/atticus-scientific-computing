# ASC project maturity and current verified scope

**Unreleased scientific research prototype — verified developer capabilities.** The target remains `0.1.0-alpha.1`; no formal alpha release or production admission is asserted. Functional engineering maturity and release designation are independent. This status summarizes the verified R36 baseline (PR #38, c112cca94febf7439472dac9f30e4cdeadbd1b1c); consult live [resumption](../state/resumption.json) for newer work.

| Capability | Verified scope at R36 |
| --- | --- |
| Exact SDK | 20 supervised Linux operation IDs, 21 capability-revision contracts, rational arithmetic, polynomials, matrices and exact inconsistency witness |
| Numerical foundations | Fixed binary64 dense solves through dimension 64, sparse stencil products, independent residual/forward-error/conditioning checks |
| Dynamics | Fixed scalar and vector adaptive decay trajectories |
| Physical models | Fixed symmetric/asymmetric 1D rod and rectangular 2D plate; computed temperature fields, separate spatial/time refinement, signed boundary powers and interval energy balances |
| FEM | DOLFINx/PETSc/MPI candidate assessment; missing dependency lock/form/native execution acceptance; execution NOT_RUN |
| Linux | Ubuntu CI and Debian 13.7 userland on shared kernel; independently booted Debian qualification open |
| Windows | Direct developer examples and scoped diagnostics; default-deny ordinary execution PROFILE_NOT_ADMITTED; six routed peer cells and repeat NOT_RUN |
| Production | Zero approved production capabilities; ordinary native dispatch, dependency release, empirical reference-data and untrusted execution held |

R36 all six required jobs passed at the submitted and merged revisions. The foundation suites discovered 572 tests; Ubuntu 549 passed/23 skipped, Windows 544 passed/28 skipped. The separate symbolic jobs passed 11 each. The retained R36 report describes 6,346 new nodal values independently compared per environment (Debian, PR CI, main CI), maximum second-solver difference 1.71e-13 K and 32 original hosted captures. These are fixed synthetic-model evidence, not experimental validation of real materials. Offline byte or numerical replay does not authenticate execution.

[PR #38](https://github.com/drop0ne/atticus-scientific-computing/pull/38) · [R36 report](https://docs.google.com/document/d/1Gk-Bxk4sbel5Uh3ew3yEVP3ZDNrZ7i2g/edit) · [R36 checkpoint](https://drive.google.com/file/d/1SpeVMmOVOP0d1n3KjUkhtXejKmVkqzMd/view) · [Numerical cycle](NUMERICAL_CYCLE.md) · [FEM review](DOLFINX_BACKEND_REVIEW.md).

## Current direction

Preserve ASC-WP-005A / ASC-SCI-S2 as the primary assignment: two-material interface benchmark with independent temperature/heat-flux continuity, conservative face conductance and energy checks. The [statistical and stochastic roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md) adds a parallel planning track, not a scientific implementation claim. Keep all original gates. A formal alpha designation requires an explicit release decision and separately documented acceptance scope; no requirement to call this working prototype merely "pre-alpha" in public-facing prose.

## Documentation registration after R36

PR #39 registered the statistical track. All six submitted jobs passed and all six merged jobs passed after retrying the recurring Ubuntu pre-readiness failure at the original deadline. The failed job and retry are preserved in [the documentation record](../state/documentation.json). No new statistical solver or empirical result was introduced. See [current documentation index](DOCUMENTATION_INDEX.md) and [next construction packet](NEXT_CONSTRUCTION_PACKET.md).
