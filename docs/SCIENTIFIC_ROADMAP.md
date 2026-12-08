# ASC scientific development roadmap — Linux-first

**ASC-SCI-ROADMAP-001 · Operator direction adopted December 8, 2026 · Planning and scheduling, not release or capability approval.**

## Objective and platform direction

ASC is intended to grow from reusable verified mathematics into an open, AI-first, provider-neutral scientific modeling and multiphysics environment with capabilities comparable in ambition to COMSOL-class modeling. This is a long-term functional goal, not a clone, present equivalence claim, or requirement to recreate mature solvers. Reuse established mathematical and scientific libraries behind independently accepted language-neutral profiles.

**Linux is primary. Debian is the preferred deployment distribution; Ubuntu remains the existing CI environment.** Current trusted arithmetic uses Linux x86-64, pinned standard-GIL CPython, procfs, util-linux prlimit and required kernel controls. Debian 13.7 x86-64 container measurements now cover the pinned interpreter and exact worker. Other host kernels and deployments require separate validation. Add a pinned supported Debian test environment; record distribution/kernel/ABI, interpreter and dependencies; reproduce foundation, worker-control probes, representative scientific workflows and refusal cases. Document reproducible installation and actual system prerequisites. Avoid unnecessary Ubuntu-specific dependencies. Do not infer Debian or arbitrary container compatibility from Ubuntu CI.

**Windows is a maintained secondary compatibility target.** Keep common mathematical contracts portable; retain existing Windows CI and scoped native tests, record unsupported operations, defects and build-specific evidence. Do not delay independent Linux scientific work while awaiting Windows-specific lab evidence. R31 recorded the required disposable offline host and guest unavailable to its Linux executor; availability elsewhere is unknown. All six routed cells and the independent repeat remain NOT_RUN. Ordinary windows-default-deny calls remain PROFILE_NOT_ADMITTED. Resume that separate conditional peer packet when the required authorized environment exists. Never lower platform admission or production gates.

## Foundation-first delivery

The current ASC-LOCAL-1 trusted Linux interface has 20 operation IDs and 21 capability-revision contracts; the R31 19-operation benchmark is historical. Advance useful foundational capabilities and independent verification before actual simulation capability. Implement small, testable slices, not an entire mathematical library in advance of the first simple simulation. Each phase requires the applicable prerequisites for its workload; unrelated mathematical or physical reference domains do not unnecessarily block it.

### 1. Exact and verified research foundations — current foundation

- Preserve the existing 20 trusted Linux operations and their independent verification.
- Complete R31 benchmark-driven improvements: exact linear inconsistency witness and bounded scalar definite polynomial integral; version changed contracts and test negative cases.
- Extend typed shapes, units/dimensions, uncertainty and precision semantics as needed; measure safe composition and overhead.

Acceptance: Reproducible local results, independent checks and no regression or inferred production promotion.

### 2. Numerical scientific foundations — fixed scaled dense and sparse trials

- Evaluate the existing asc-python-numerical candidate profile and its applicable dependencies, runtime and execution gates.
- Add approximate scalar/array semantics, larger dense/sparse matrices, conditioning/residuals, error tolerances, multivariate derivatives, vectors/tensors, quadrature, optimization, probability and uncertainty propagation in bounded slices.
- Test independent analytic and numerical cases, ill-conditioned problems and explicit solver failures.

Acceptance: Scoped numerical backend acceptance and appropriate resource controls; evidence for mathematical operations required by the first simulation.

### 3. Time evolution and dynamical systems — fixed scalar and vector trials

- Introduce typed initial-value models, bounded ODE integration, adaptive time steps, events, trajectories and parameter studies.
- Evaluate suitable SciPy or separate Julia/SciML profiles; verify analytic references, stability, convergence and relevant invariants.

Acceptance: Actual computed time histories and independent error evidence on a supported Linux build.

### 4. First verified physical simulation — fixed 1D rod

- Implement a small time-dependent heat diffusion benchmark, initially constant-property 1D conduction with explicit geometry, units, coefficients and initial/boundary conditions.
- Use an independently reviewed discretization/backend; compare analytic or manufactured solution, refine spatial and temporal grids separately, and evaluate error and energy balance where applicable.
- Preserve computed time-indexed fields, coordinates and numerical evidence, including failure/nonconvergence.

Acceptance: Applicable mathematical prerequisites and simulation profile accepted; reproducible solved fields and convergence evidence.

### 5. Spatial PDE and finite element modeling — fixed transient and steady conduction

- Evaluate existing asc-native-dolfinx and full native solver/mesh dependency closure. Reuse appropriate finite element, finite volume or other mature methods.
- Support geometry, mesh/topology, material laws, boundary/initial conditions, discretization and diagnostics in 1D, 2D and 3D; add stationary, transient and frequency-domain models with applicable evidence.

R37 used a cell-centred finite-volume mesh for two materials with unequal conductivity and heat capacity. Seven transient partitions include the homogeneous limit. The finest 16 × 12 spatial grid matched the continuum reference within 0.009928 K, and the time refinement orders were 2.00093 and 2.00023. A versioned descriptor validated the model, mesh and output controls for a second steady Poisson calculation with piecewise internal heat generation. Both measured space-refinement orders for that calculation were 2.00000. [Transient model and original measurements](THERMAL_INTERFACE_BENCHMARK.md) · [Steady model and original measurements](THERMAL_POISSON.md)

The axial part of the first transient field is affine in thermal resistance, so its normal flux is constant along the interface at a given time. The next proposed benchmark introduces genuine variation in this flux along the interface. Its manufactured temperature should include independent x and y contributions that do not factor into a single product. Verify both one-sided temperature traces and every transverse face's signed power against a separate reference. Equal whole-edge integrals can conceal an incorrect permutation of face values.

Acceptance: Independent spatial/time refinement, residual, convergence, units and physical-balance checks on public benchmarks.

### 6. Coupled multiphysics and scientific exploration — planned

- Extend to independently verified coupled material, thermal, mechanical, electromagnetic and other applicable models through benign public benchmarks.
- Add parameter sweeps, uncertainty, sensitivity, field visualization, adaptive refinement, checkpoint/restart and separately reviewed parallel/accelerator profiles where justified.
- Separate established models and hypotheses, preserving applicability, calibration and limits.

Acceptance: Reproducible coupled modeling in explicitly supported domains; no blanket COMSOL equivalence or physics certification.

## Scientific state, time and parameter axes

Represent a physical state as S(x,y,z,t;θ), where x,y,z are spatial coordinates, t is an explicitly defined time coordinate and θ is an independent parameter tuple. A state may contain temperature, displacement, stress or other scalar/vector/tensor fields. Record coordinate frames, units, mesh topology, field location, nonuniform/adaptive time steps and parameter axes independently. Additional mathematical dimensions are not automatically additional physical spatial or temporal dimensions.

Define equations, material laws, geometry, initial and boundary conditions, applicable regime and assumptions. Preserve actual solved fields and diagnostics in versioned local artifacts with explicit shapes, units, dtype, coordinate/time/parameter axes, schema, hashes, solver identity and run/restart lineage. Evaluate interoperable mesh and scientific array formats separately. Large arrays belong in bounded artifact storage, not the small JSON control channel. Visualization is a derived view, not a substitute for computation. Keep unpublished and restricted data outside public records.

## Resource and backend evolution

The existing exact worker's 5 s / 128 MiB / 64 KiB ceilings and narrow syscall scope are not a simulation runtime. Preserve them. Introduce independently reviewed numerical and simulation execution profiles with justified bounded deadlines, memory/CPU/output/storage quotas, controlled scientific files and native libraries, safe cancellation and restart, and separately reviewed parallel execution when required. Retain enforceable network/filesystem and process boundaries; no arbitrary code dispatch or insecure fallback. Pin compatible toolchains per profile, not silently change orchestration runtime.

Use the existing numerical, symbolic, Julia dynamics and DOLFINx candidate profiles as evaluation starting points. Review applicable dependency closure, licenses/provenance, runtime compatibility, resource enforcement and per-capability evidence before admission. No dependency is approved here. Keep mathematical validity, numerical accuracy, physical consistency and empirical validation separate. Verify units, initial/boundary conditions, discretization, independent error and convergence checks, uncertainty, conservation laws and model/reference applicability. A converged solver does not establish scientific truth. Preserve UNKNOWN, NOT_RUN and NOT_APPLICABLE.

## Supplementary statistical sciences track

R37 exercised fixed covariance and distribution cases, a named seeded stream with exact restart, and Markov and scalar Ornstein–Uhlenbeck transitions under ASC-WP-011A. Separately bound fixtures used accepted draws for keyed synthetic scoring and a four-tick directed simulation under the applicable 012A and 013A slices. A wider statistical or behavioral model requires its own evidence and authorization. [Statistical roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md) · [Synthetic measurement](SYNTHETIC_MEASUREMENT_TRIAL.md)

## Current routing

**ASC-WP-005A remains the primary packet.** R34 supplied dense, sparse and time-evolution checks. R35 and R36 established the homogeneous rod, multimode asymmetric rod and rectangular plate. R37 supplies two-material finite-volume conservation, separately checked steady conduction and reusable fixed thermal descriptors. The next construction cycle proposes the nonseparable interface benchmark above, subject to preregistration and the fixed profile's existing resource limits. Independent Debian boot, Windows peer qualification and the DOLFINx/PETSc/MPI runtime remain separate. [Complete R37 captures](../evidence/interface_statistics_001/manifest.json) · [Next packet](NEXT_CONSTRUCTION_PACKET.md) · [FEM profile review](DOLFINX_BACKEND_REVIEW.md)

Read the [machine-readable roadmap](../state/scientific_roadmap.json), live [resumption](../state/resumption.json), [construction state](../state/workspace_construction.json), [backend profiles](../state/backend_profiles.json), [scientific verification](SCIENTIFIC_VERIFICATION.md), [research benchmark](RESEARCH_REUSE_BENCHMARK.md) and [runtime compatibility](RUNTIME_COMPATIBILITY.md). Update actual phase evidence as work progresses. This document supplies direction, not execution permission, provisioning authority or completion evidence.


## Entry to F2

The first ODE fixture is dimensionless decay on 0 ≤ t ≤ 1, with u′ = −u and u(0) = 1. Specify float64 state and a strictly increasing output-time axis at 0, 0.25, 0.5, 0.75 and 1. Compare every returned sample against exp(−t), using a separately evaluated high-precision reference; report maximum absolute and relative errors. Tighten tolerances in a separate run. Check positive monotonically decreasing values and preserve failure to reach the final time. Keep requested output times distinct from the solver’s internal adaptive steps. Record internal-step counts, rejection counts and function evaluations only when the backend exposes them.

R34 exercises the fixed synthetic ODE fixtures under a bounded native profile with verified deterministic failure and recovery. The first heat benchmark then adds physical units, diffusivity, geometry and boundary data. Validate a sine mode with homogeneous Dirichlet boundaries against its analytic time-indexed temperature field and perform independent spatial and temporal refinement. [Machine-readable milestones](../state/scientific_roadmap.json)

## S1 specification and measured result

Use a rod of length $L$ metres with a specified positive constant diffusivity $a$ in square metres per second. Record temperature relative to a specified reference in kelvin. Prescribe zero temperature difference at both ends and an initial difference $A\sin(\pi x/L)$, where $A$ is in kelvin. The continuum comparison is $A\exp[-a(\pi/L)^2t]\sin(\pi x/L)$. Choose all dimensional constants, output times, refinement levels and tolerances before the first actual simulation.

For $n$ interior nodes take $h=L/(n+1)$. R34 verified the dimensionless tridiagonal operator $K$ with diagonal 2 and adjacent entries −1. Assemble the evolution law $\dot T=-(a/h^2)KT$. On this mesh the sampled sine has eigenvalue $4\sin^2(\pi/(2(n+1)))$ for $K$. Use the corresponding semi-discrete decay to isolate the time integrator's error on each fixed mesh. Then compare to the continuum reference across independently refined meshes with time error controlled. Check units, boundary values, stable decay, heat flux or an appropriate discrete energy balance, and persist time-indexed fields. R35 accepts this fixed synthetic benchmark on the measured Linux profile. The [heat guide](HEAT_ROD_BENCHMARK.md) records the limits, outputs and replay procedure. [Spatial operator](SPARSE_STENCIL_TRIAL.md) · [F2 trajectory evidence](TIME_EVOLUTION_TRIAL.md)
