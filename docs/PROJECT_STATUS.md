# ASC project maturity and current verified scope

## R45 accepted with findings · December 15, 2026

[Exact factorization and X44](INTEGRATED_RESEARCH.md) are accepted in separate registered developer event scopes at [`f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). [Scientific acceptance](R45_ACCEPTANCE.md) records the independent review limits. The Manager accepted R46-A03 candidate evidence with findings and withheld integrated acceptance on main at 7520887. [R46-A04 candidate review](R46_INTEGRATION.md) is pending. All nine holds remain in force.

## Earlier R44 scope

[PR #48](https://github.com/drop0ne/atticus-scientific-computing/pull/48) merged at [`fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80`](https://github.com/drop0ne/atticus-scientific-computing/commit/fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80). The [Manager decision](https://github.com/drop0ne/atticus-scientific-computing/pull/48#issuecomment-7720981591) admits only the reviewed developer event and its 312 registered terminal records. Each new invocation requires separate authority. [Scope and limits](R44_ACCEPTANCE.md) · [Qualification](R44_QUALIFICATION.md)

**Earlier R42 scope.** An optional sidecar records trusted synthetic Gaussian and Student-t conditioning, one coordinate per step from 3-D to 2-D to 1-D. Only the registered developer capture is admitted. The historical readiness timeout remains unexplained. [Manager decision, evidence and holds](R42_ACCEPTANCE.md)

**Unreleased scientific research prototype.** The steady three-layer reference began with a nonuniform six-cell rod and two material interfaces. Eight transient histories covered spatial and temporal refinement, a homogeneous control and an equal-diffusivity control. Four synthetic Gaussian and Student-t laws produced 6,144 original rows across 32 independently replayed shards. All 64 preregistered comparisons passed. [Layered heat verification](../docs/LAYERED_TRANSIENT_VERIFICATION.md) · [Elliptical trial](../docs/ELLIPTICAL_CONDITIONING_CONTRACT.md) · [Local evidence](../evidence/r40_verification/local.json)

| Capability | Measured scope or remaining requirement |
| --- | --- |
| Exact SDK and packaging | 20 supervised Linux operation IDs and 21 capability-revision contracts. The first package trial failed while setting up the virtual environment before installation. The retry with the resolved CPython 3.14.10 executable reproduced the wheel, exercised all 21 installed contracts and malformed inputs, and verified removal. [Both attempts](../evidence/r38_linux_devkit_001/attempts.json) · [Package guide](LINUX_DEVELOPER_PACKAGE.md) |
| Numerical foundations | Dense binary64 solves through dimension 64, sparse stencil products, independent residual and error checks, scalar and vector adaptive trajectories. |
| Fixed physical benchmarks | Symmetric/asymmetric rods and a homogeneous rectangular plate. R37 adds seven two-material interface partitions and a second steady layered Poisson problem. R38 adds a three-mode transient whose signed normal heat flow varies along the contact. Six complete field histories verify 3,312 cell temperatures, both material budgets and each contact strip. [Nonseparable benchmark](NONSEPARABLE_HEAT.md) · [Interface evidence](THERMAL_INTERFACE_BENCHMARK.md) · [Poisson evidence](THERMAL_POISSON.md) |
| Synthetic statistics and measurement | Fixed covariance/PSD checks, a 512-pair stream and restart, Markov powers, OU moments, a two-scale measurement fixture and a four-tick directed simulation. Three further Gaussian copula cases each retain 512 pairs, marginal, quadrant and concordance checks and stream restart. All parameters are synthetic. [Gaussian copulas](GAUSSIAN_COPULA.md) · [Statistical trial](STATISTICAL_FOUNDATIONS.md) · [Downstream trial](SYNTHETIC_MEASUREMENT_TRIAL.md) |
| R39 fixed synthetic studies | On the finest spatial mesh the continuum temperature error was 0.0391823 K. The spatial and temporal refinement orders were 1.7005, 1.9318 and 2.0010, 2.0002, respectively. At zero latent scatter, the registered same-tail count was 92 against a minimum of 71. |
| R40 internal scientific components | Two exact Linux developer-wheel builds produced identical bytes. Offline qualification exercised 21 installed contract revisions, five CLI cases and removal on Debian GNU/Linux 13 (trixie) with a shared kernel. [Versioned catalogue](../state/internal_scientific_components.json) · [Wheel receipt](../evidence/r40_linux_devkit_001/qualification.json) |
| FEM | DOLFINx, PETSc, MPI, form compilation and the Debian-native dependency closure require separate qualification. FEM execution remains NOT_RUN. |
| Platform qualification | Debian 13.7 userland shares the host kernel. Independently booted Debian and the six routed Windows peer cells plus their repeat remain open. Ordinary Windows default-deny execution returns PROFILE_NOT_ADMITTED. |
| Release | Formal alpha designation, production dependency approval, empirical validation and untrusted/public execution remain held. |

## Historical R37 evidence

R37 added the uniform-flux two-material transient, the steady Poisson benchmark, statistical foundation cases, and the fixed measurement and simulation derivation. Its archived cycle at `c6696e9557c73f6ffd62be5555071aa9c8731cbb` retains 27 captures plus their manifest. The R37 acceptance records bind their original statistics and measurement receipts. [R37 manifest](../evidence/interface_statistics_001/manifest.json) · [Hosted predecessor checkpoint](https://drive.google.com/open?id=1bQr-icCmvp_tTIfT5fYqw2Dn6le5tFQ8)

## Historical R36 evidence

R36 all six required jobs passed at the submitted and merged revisions. The foundation suites discovered 572 tests; Ubuntu 549 passed/23 skipped, Windows 544 passed/28 skipped. The separate symbolic jobs passed 11 each. The retained R36 report describes 6,346 new nodal values independently compared per environment (Debian, PR CI, main CI), maximum second-solver difference 1.71e-13 K and 32 original hosted captures. These are fixed synthetic-model evidence, not experimental validation of real materials. Offline byte or numerical replay does not authenticate execution.

[PR #38](https://github.com/drop0ne/atticus-scientific-computing/pull/38) · [R36 report](https://docs.google.com/document/d/1Gk-Bxk4sbel5Uh3ew3yEVP3ZDNrZ7i2g/edit) · [R36 checkpoint](https://drive.google.com/file/d/1SpeVMmOVOP0d1n3KjUkhtXejKmVkqzMd/view) · [Numerical cycle](NUMERICAL_CYCLE.md) · [FEM review](DOLFINX_BACKEND_REVIEW.md).

## Current direction

The handoff closes this construction milestone after exact-revision hosted CI, recovery and publication readback. Independently booted Debian, the Windows routed-peer cells and external repeat, FEM, empirical validation, dependency admission, general or untrusted execution, production and a formal alpha designation retain their separate gates. [Operator handoff](../docs/NEXT_CONSTRUCTION_PACKET.md)

## Documentation registration after R36

PR #39 registered the statistical track. All six submitted jobs passed and all six merged jobs passed after retrying the recurring Ubuntu pre-readiness failure at the original deadline. The failed job and retry are preserved in [the documentation record](../state/documentation.json). No new statistical solver or empirical result was introduced. See [current documentation index](DOCUMENTATION_INDEX.md) and [next construction packet](NEXT_CONSTRUCTION_PACKET.md).
