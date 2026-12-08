# ASC project maturity and current verified scope

**Unreleased scientific research prototype.** The proposed release target is `0.1.0-alpha.1`. The R37 Debian userland scientific cycle ran and replayed at producer `c6696e9557c73f6ffd62be5555071aa9c8731cbb`, with 27 capture hashes. The submitted and merged CI jobs belong to their respective revisions in GitHub and the public checkpoint. [Complete scientific capture manifest](../evidence/interface_statistics_001/manifest.json) · [Live resumption state](../state/resumption.json)

| Capability | Measured scope or remaining requirement |
| --- | --- |
| Exact SDK and packaging | 20 supervised Linux operation IDs and 21 capability-revision contracts. The offline developer-wheel trial compared repeated builds and exercised installation, installed requests, malformed inputs and removal on shared-kernel Debian. [Package guide](LINUX_DEVELOPER_PACKAGE.md) |
| Numerical foundations | Dense binary64 solves through dimension 64, sparse stencil products, independent residual and error checks, scalar and vector adaptive trajectories. |
| Fixed physical benchmarks | Symmetric/asymmetric rods and a homogeneous rectangular plate. R37 adds seven two-material interface partitions and a second steady layered Poisson problem. Every interface cell, both material inventories and each side's heat transfer are checked. [Interface evidence](THERMAL_INTERFACE_BENCHMARK.md) · [Poisson evidence](THERMAL_POISSON.md) |
| Synthetic statistics and measurement | Fixed covariance/PSD checks, a 512-pair stream and restart, Markov powers, OU moments, a two-scale measurement fixture and a four-tick directed simulation. All parameters are synthetic. [Statistical trial](STATISTICAL_FOUNDATIONS.md) · [Downstream trial](SYNTHETIC_MEASUREMENT_TRIAL.md) |
| FEM | DOLFINx, PETSc, MPI, form compilation and the Debian-native dependency closure require separate qualification. FEM execution remains NOT_RUN. |
| Platform qualification | Debian 13.7 userland shares the host kernel. Independently booted Debian and the six routed Windows peer cells plus their repeat remain open. Ordinary Windows default-deny execution returns PROFILE_NOT_ADMITTED. |
| Release | Formal alpha designation, production dependency approval, empirical validation and untrusted/public execution remain held. |

## Historical R36 evidence

R36 all six required jobs passed at the submitted and merged revisions. The foundation suites discovered 572 tests; Ubuntu 549 passed/23 skipped, Windows 544 passed/28 skipped. The separate symbolic jobs passed 11 each. The retained R36 report describes 6,346 new nodal values independently compared per environment (Debian, PR CI, main CI), maximum second-solver difference 1.71e-13 K and 32 original hosted captures. These are fixed synthetic-model evidence, not experimental validation of real materials. Offline byte or numerical replay does not authenticate execution.

[PR #38](https://github.com/drop0ne/atticus-scientific-computing/pull/38) · [R36 report](https://docs.google.com/document/d/1Gk-Bxk4sbel5Uh3ew3yEVP3ZDNrZ7i2g/edit) · [R36 checkpoint](https://drive.google.com/file/d/1SpeVMmOVOP0d1n3KjUkhtXejKmVkqzMd/view) · [Numerical cycle](NUMERICAL_CYCLE.md) · [FEM review](DOLFINX_BACKEND_REVIEW.md).

## Current direction

The next proposed ASC-WP-005A benchmark is a nonseparable 2D field with normal heat flow that varies along the material interface. The independent statistical proposal is a fixed Gaussian copula with a separately registered reference and sampling budget. Release engineers can continue the exact SDK qualification on an independently booted Debian machine when one is available. [Next construction packet](NEXT_CONSTRUCTION_PACKET.md)

## Documentation registration after R36

PR #39 registered the statistical track. All six submitted jobs passed and all six merged jobs passed after retrying the recurring Ubuntu pre-readiness failure at the original deadline. The failed job and retry are preserved in [the documentation record](../state/documentation.json). No new statistical solver or empirical result was introduced. See [current documentation index](DOCUMENTATION_INDEX.md) and [next construction packet](NEXT_CONSTRUCTION_PACKET.md).
