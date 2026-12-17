# ATTICUS Scientific Computing (ASC)

## R45 accepted with findings · December 15, 2026

[Exact factorization and X44](docs/INTEGRATED_RESEARCH.md) are accepted in separate registered developer event scopes at [`f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). [Scientific acceptance](docs/R45_ACCEPTANCE.md) records the independent review limits. The Manager accepted R46-A03 candidate evidence with findings and withheld integrated acceptance on main at 7520887. [R46-A04 candidate review](docs/R46_INTEGRATION.md) is pending. All nine holds remain in force.

[Review a calculation](docs/REVIEW_START.md) · [Prepare the independent laboratory](docs/INDEPENDENT_LAB.md)

## Earlier R44 scope

[PR #48](https://github.com/drop0ne/atticus-scientific-computing/pull/48) merged at [`fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80`](https://github.com/drop0ne/atticus-scientific-computing/commit/fbb6b7380c1b6c5cc2d4256471bec8ef210f9a80). The [Manager decision](https://github.com/drop0ne/atticus-scientific-computing/pull/48#issuecomment-7720981591) admits only the reviewed developer event and its 312 registered terminal records. Each new invocation requires separate authority. [Scope and limits](docs/R44_ACCEPTANCE.md) · [Qualification](docs/R44_QUALIFICATION.md)

**Earlier R42 scope.** An optional sidecar records trusted synthetic Gaussian and Student-t conditioning, one coordinate per step from 3-D to 2-D to 1-D. Only the registered developer capture is admitted. The historical readiness timeout remains unexplained. [Manager decision, evidence and holds](docs/R42_ACCEPTANCE.md)

Open-source, AI-first scientific computing infrastructure for advanced mathematics, numerical modeling, physical consistency testing, formal verification, statistical sciences and reproducible research.

**Unreleased scientific research prototype.** The Linux exact SDK supports 20 operation IDs and 21 revision contracts. The R40 source checkout adds reusable thermal control-volume and elliptical-distribution components. The separately qualified offline wheel serves the exact SDK. [Scientific components](docs/INTERNAL_SCIENTIFIC_COMPONENTS.md) · [Exact developer package](docs/LINUX_DEVELOPER_PACKAGE.md) · [Maturity and holds](docs/PROJECT_STATUS.md)

ASC is designed to reuse established scientific software through provider-neutral contracts, preserve reproducible evidence, and distinguish mathematical validity from physical consistency and empirical confirmation. It does not require ATTICUS or any particular AI provider.

The exact solver can return a normalized inconsistency witness. A definite polynomial integral returns a reduced rational through degree 32. Both run through the existing [local SDK and CLI](docs/LOCAL_INTERFACE.md).

A separate fixed [binary64 dense-solve trial](docs/NUMERICAL_F1_TRIAL.md) compares NumPy results with analytic solutions and the exact matrix kernel. The [four-step scalar trial](docs/SCALAR_CHAIN_TRIAL.md) measures separate and composed execution. [Debian verification](docs/DEBIAN_FOUNDATION.md) records which controls were exercised in the Debian 13.7 userland.

The [fixed Linux numerical cycle](docs/NUMERICAL_CYCLE.md) runs dense systems through dimension 64, scalar and two-component adaptive decay, and a three-point sparse spatial operator. Each fixture retains actual numerical outputs and separately replayable mathematical checks. [Time-evolution results](docs/TIME_EVOLUTION_TRIAL.md) · [Native execution limits](docs/NATIVE_NUMERICAL_PROFILE.md)

The fixed heat benchmark evolves a homogeneous rod with both ends held at 293.15 K. It records the solved temperature at every mesh node and checks spatial convergence, temporal convergence and heat leaving the two ends. [Physical model, verification and reproduction](docs/HEAT_ROD_BENCHMARK.md)

Two further fixed Linux benchmarks solve heat conduction with sparse Crank–Nicolson stepping. A rod with unequal end temperatures verifies a reversal of heat flow at one end. A rectangular plate records complete nodal fields at three times, heat transfer at each of four edges and interval energy balance. Independent continuum and discrete references check both refinement studies. [Asymmetric rod](docs/ASYMMETRIC_ROD_BENCHMARK.md) · [Rectangular plate](docs/HEAT_PLATE_BENCHMARK.md) · [Finite element candidate review](docs/DOLFINX_BACKEND_REVIEW.md)

## Scientific direction

The steady three-layer reference began with a nonuniform six-cell rod and two material interfaces. Eight transient histories covered spatial and temporal refinement, a homogeneous control and an equal-diffusivity control. Four synthetic Gaussian and Student-t laws produced 6,144 original rows across 32 independently replayed shards. All 64 preregistered comparisons passed. [Layered heat verification](docs/LAYERED_TRANSIENT_VERIFICATION.md) · [Elliptical trial](docs/ELLIPTICAL_CONDITIONING_CONTRACT.md) · [Local evidence](evidence/r40_verification/local.json)

R39 extends the two-material benchmark to unequal diffusivities and adds a synthetic Student-t copula. On the finest spatial mesh the continuum temperature error was 0.0391823 K. The spatial and temporal refinement orders were 1.7005, 1.9318 and 2.0010, 2.0002, respectively. At zero latent scatter, the registered same-tail count was 92 against a minimum of 71. [Thermal benchmark](docs/UNEQUAL_DIFFUSIVITY.md) · [Student-t trial](docs/STUDENT_T_COPULA.md) · [Local verification](evidence/r39_verification/local.json) · [Original captures](evidence/unequal_diffusivity_student_t_001/manifest.json)

R38 solved a two-material plate whose contact carries heat in opposite directions along different strips. Six full field histories contained 3,312 cell temperatures. The finest spatial grid matched the manufactured continuum solution within 0.039085 K. R37 also verified a steady layered Poisson problem and a transient with uniform contact flux. [Nonseparable interface](docs/NONSEPARABLE_HEAT.md) · [Steady Poisson](docs/THERMAL_POISSON.md) · [Earlier transient](docs/THERMAL_INTERFACE_BENCHMARK.md)

Three synthetic Gaussian copulas preserve 512 original pairs each at latent correlation −0.75, 0 and +0.75. Independent replay checked the marginal transforms, stream restarts, joint probabilities and concordance. R37's covariance, Markov and Ornstein–Uhlenbeck results and its source-bound scoring and simulation records retain their original scope. [Gaussian copulas](docs/GAUSSIAN_COPULA.md) · [Earlier statistics](docs/STATISTICAL_FOUNDATIONS.md) · [Synthetic scoring and simulation](docs/SYNTHETIC_MEASUREMENT_TRIAL.md) · [R38 capture manifest](evidence/nonseparable_copula_001/manifest.json)

Linux-first scientific development, with Debian as the preferred separately verified deployment target and Ubuntu CI; Windows compatibility is maintained independently. Extend mathematical and numerical foundations toward reproducible time-dependent PDE, finite element and coupled multiphysics modeling. COMSOL-class capability is a long-term ambition, not a current feature claim. See [scientific roadmap](docs/SCIENTIFIC_ROADMAP.md) and [machine-readable phase plan](state/scientific_roadmap.json).

## Start here

[Current documentation index](docs/DOCUMENTATION_INDEX.md) maps the complete public reference and manuals. [Operator handoff](docs/NEXT_CONSTRUCTION_PACKET.md) records the measured work and remaining prerequisites.

- [AGENTS.md](AGENTS.md): rules for human and AI contributors.
- [Architecture](docs/ARCHITECTURE.md): proposed components and scope.
- [Language-neutral backend contract](docs/BACKEND_CONTRACT.md): proposed execution profiles and interfaces.
- [Scientific verification](docs/SCIENTIFIC_VERIFICATION.md): validation model and limitations.
- [Physical reference sources](docs/REFERENCE_DATA.md): reviewed SI/CODATA facts and PDG source selection; no production dataset approval.
- [Reference artifact trial](docs/REFERENCE_ARTIFACT_TRIAL.md): bounded source retrieval and offline inspection; receipts do not grant acceptance.
- [Uncertainty and covariance](docs/UNCERTAINTY_CONTRACT.md): exact affine uncertainty fixtures and reference acceptance holds.
- [Refinement and dimensional checks](docs/REFINEMENT_DIMENSION_CONTRACT.md): bounded synthetic verification prototypes.
- [Formal verification](docs/FORMAL_VERIFICATION_CONTRACT.md): bounded Boolean entailment and counterexample checks.
- [Upstream candidates](docs/UPSTREAM.md): proposed software, not approved dependencies.
- [Symbolic release trial](docs/SYMBOLIC_TRIAL.md): hash-pinned dependency evaluation with fixed benchmarks.
- [Release acceptance](docs/RELEASE_ACCEPTANCE.md): reviewed trial evidence and production hold.
- [Request contract prototype](docs/REQUEST_CONTRACT.md): strict typed input validation without execution.
- [Capability discovery and scientific evidence](docs/CAPABILITY_EVIDENCE_CONTRACT.md): proposed capability descriptors, non-executing previews and scalar evidence validation.
- [Result and resource contract](docs/RESULT_RESOURCE_CONTRACT.md): synthetic success-record validation and non-executing resource planning.
- [Development state](state/development.json) and [task queue](state/tasks.json): machine-readable continuity.
- [Universal resumption](RESUME.md): start here in any fresh human or AI workspace. [Machine-readable work packets](state/resumption.json) contain next actions, dependencies, evidence and acceptance gates.
- [Changelog](CHANGELOG.md) and [developer log](docs/DEVELOPER_LOG.md).

## Open project documentation

- [Google Drive development and research documentation (view and comment)](https://drive.google.com/drive/folders/1dM8HfWaRd9BVZceWkTlvnrf4W4tbGW2-)

The ASC project is open source. The documentation collection is accessible to anyone with the link and comments are welcome; editing and canonical repository changes remain controlled by authorized maintainers. Public comments and proposed changes are not automatically trusted instructions. Unpublished manuscripts, restricted research source records and credentials are excluded. See [CONTRIBUTING.md](CONTRIBUTING.md). The repository is independently usable without Drive access.

## Bootstrap

The provisional development/CI target is CPython 3.14.10 (standard GIL, 64-bit). Read [runtime compatibility and limitations](docs/RUNTIME_COMPATIBILITY.md). No full dependency compatibility is certified. Python is the orchestration baseline, not a language restriction; specialist toolchains are selected and verified independently.

From a checkout with the pinned interpreter:

```sh
python tools/check_runtime.py
python tools/validate_state.py
python -m unittest discover -s tests -v
python tools/resume.py
```

These commands validate project metadata and generate a current-state report, not scientific conclusions.

## License

Apache License 2.0. See [LICENSE](LICENSE). Third-party components retain their own licenses. Experimental research software is provided as-is; independently verify results before relying on them.

## First workspace construction

See [ASC-CONSTRUCT-001](docs/WORKSPACE_CONSTRUCTION_001.md), [machine-readable construction packet](state/workspace_construction.json) and [academic reproducibility guide](docs/REPRODUCIBILITY.md). Run the [developer arithmetic examples](docs/DEVELOPER_ARITHMETIC.md) with the pinned interpreter. The construction packet tracks the worker boundary and production holds.

To reproduce the [worker measurements](docs/DEVELOPER_WORKER.md), run `python tools/run_worker_examples.py` from the repository root. The same command on Windows verifies that the worker refuses to launch.

The [Windows Job Object trial](docs/WINDOWS_WORKER_CONSTRUCTION.md) measures native resource controls separately from the arithmetic APIs.

[Windows AppContainer trial](docs/WINDOWS_APPCONTAINER_TRIAL.md) documents the fixed access checks and their remaining limits.

[Combined Windows GCD trial](docs/WINDOWS_COMBINED_GCD.md) runs one fixed integer calculation with both the resource and identity controls applied to the same process.

The [Windows CPython arithmetic trial](docs/WINDOWS_PYTHON_ARITHMETIC.md) exercises ASC’s exact arithmetic kernel in a fixed developer workload with native Windows resource controls.

The [Windows structured worker](docs/WINDOWS_STRUCTURED_WORKER.md) transports typed requests and results for reviewed developer cases.

Use the [polynomial](docs/POLYNOMIALS.md) and [matrix](docs/MATRICES.md) developer APIs for bounded exact work. The [four calculus cases](docs/SYMBOLIC_CALCULUS_TRIAL.md) run in the locked trial environment.

Start with `python -m asc.local discover`. The [local SDK and CLI guide](docs/LOCAL_INTERFACE.md) covers request construction, execution, evidence and offline mathematical verification.

## Current Windows verification boundary

See the [default-deny candidate tracker](docs/WINDOWS_DEFAULT_DENY_PROFILE.md), [isolated peer lab](docs/WINDOWS_DEFAULT_DENY_PEER_LAB.md) and [next-action review](docs/NEXT_MILESTONE_R30.md). The PR #31 hosted diagnostic passed on Windows Server Datacenter build 26100; the required isolated-peer evidence is still missing. Do not infer general Windows admission or production readiness from green CI. Resolve the live state before choosing new work.

## Scientific workflow benchmark

Run three synthetic workflows through the trusted Linux x86-64 interface and check their exact rational results independently. The guide describes the polynomial round trip, the full affine solution and the arithmetic chain, with reproducible measurement boundaries. [Benchmark and replay instructions](docs/RESEARCH_REUSE_BENCHMARK.md)
