# ASC-CONSTRUCT-001 — First workspace construction packet

**Target:** `0.1.0-alpha.1` (unreleased). **Status:** trusted developer milestone implemented. See the phase records and verified CI for each platform. Production acceptance is held. **Current primary assignment at R36:** ASC-WP-005A / ASC-SCI-S2; ASC-WP-006A was the original construction assignment and retains independent qualification work. Related kernel and benchmark packets ASC-WP-008A/009A remain blocked for production until applicable gates pass. The machine-readable controlling packet is [state/workspace_construction.json](../state/workspace_construction.json).

## Objective

Move from non-executing interface and verification prototypes to real, reproducible local mathematical computation and verified worker controls. Python 3.14.10 x64 (standard GIL) remains the provisional orchestrator, not a language restriction. Start with the smallest useful executable slice; do not regenerate the entire foundation. Use trusted development harnesses before any general-purpose dispatcher. A new workspace must verify actual tool access and operator authorization; this packet is not permission.

## Execution order

### C001-A — Restore and verify

- Read live AGENTS.md, RESUME.md, state/development.json, state/resumption.json, this packet and required specifications. Verify repository, actual branch/head, open PRs, CI, exact runtime and worktree; preserve dirty work.
- Run foundation state validation and existing tests; reconcile R15 public checkpoint and report degraded access. Confirm current operator authorization.

Acceptance:
- Grounded exact starting revision and clean/understood worktree.
- All existing mandatory gates pass or blockers recorded; no guessed execution or permission.

### C001-B — Build actual developer-only arithmetic core

- Implement internal exact addition, multiplication, division and nonnegative GCD corresponding to the existing proposed descriptors, using stdlib Fraction and math.gcd; retain rational canonical encodings and gcd(0,0)=0.
- Keep initial execution in explicit trusted development/test harnesses with fixed reviewed operations and synthetic inputs. No public/remote dispatch, eval, dynamic import, command supplied by request or arbitrary expression parser. Do not register production capabilities.
- Specify output-bound behavior before coding: 128-digit input components can produce larger results; test overflow and return an explicit bounded error rather than truncate, round or mislabel exactness.
- Add independent integer cross-product and Euclidean-algorithm oracles, analytic examples, domain, sign, zero, reduction, metamorphic and boundary tests. Record actual invocation, versions and results.

Acceptance:
- Real local mathematical computation reproduced on supported test environments; no fixture-only claim of a solver run.
- Independent exact expected values, explicit errors, docs and tests. Keep experimental interface separate from production registry.

### C001-C — Construct worker boundary and measured result path

- Threat-model trusted developer input versus untrusted input; choose documented OS mechanisms. Start with one platform if necessary, report the other as unavailable until separately verified.
- Implement fixed reviewed worker protocol, supervisor, monotonic deadline, full process-tree cleanup, hard memory limit, bounded output, restricted filesystem, network denial and environment allowlist. Verify availability and enforcement before accepting untrusted work; no insecure fallback.
- Bind real execution results to exact request bytes, actual worker/toolchain/dependency identities, observations, measured resource usage and distinct scientific check outcomes. Use a new verified development-result path; never reuse SYNTHETIC_FIXTURE to certify a real run.
- Exercise synthetic timeout, memory exhaustion, descendant cleanup, output flood, denied I/O, malformed/oversized payload, cancellation and unsupported-platform cases; measure and report resource evidence. No new network-facing service.

Acceptance:
- Actual platform-specific control evidence, not only a resource planner or subprocess timeout. Any unavailable control denies the corresponding execution scope.
- Trusted development results and errors reproducible; no production approval inferred.

### C001-D — Dependency acceptance and first integrated capability gate

- Revisit SymPy 1.14.0/mpmath 1.3.0 provenance, advisories, documented runtime support, licensing and exact artifact closure. Resolve or explicitly retain each production hold; no silent downgrade, prerelease, or assumption that passing trials proves upstream support.
- Use stdlib exact operations as independent reference where applicable; integrate reviewed SymPy only for capabilities that benefit from it and only after appropriate approval. Do not bind first trusted arithmetic to unresolved PDG/CODATA rights or a general theorem-prover integration.
- Update versioned registry/validator state-transition rules with explicit evidence, preserve production gates and independent scientific statuses. Require actual per-capability checks, platform/resource acceptance and maintainer scope decision before enabling any active production capability.
- Run exact-head Linux/Windows foundation and symbolic trial workflows plus new implementation/worker tests on each claimed supported platform. Add complete usage, function/API, developer and reproducibility documentation; checkpoint each PR and failure.

Acceptance:
- At least one independently verified local experimental computation path, with clearly stated supported platforms and limits, or precise HOLD with evidence. Production registration only if every applicable gate is actually resolved and authorized.
- No full-stack compatibility, physics certification or release claim from partial evidence.

## Boundary and release decision

The proposed arithmetic descriptor IDs are math.rational.add, math.rational.multiply, math.rational.divide and math.integer.gcd. They were not registered capabilities at the original handoff; current trusted scope is documented in [LOCAL_INTERFACE.md](LOCAL_INTERFACE.md). Use established standard-library exact arithmetic as the first executable reference; this choice avoids requiring a new scientific package for simple arithmetic. It does not approve SymPy, waive resource controls for untrusted inputs or alter the existing candidate-only foundation validator silently. Separate the developer-test path from production dispatch and explicitly evolve state contracts as evidence is delivered. A real production-ready slice may require multiple PRs. No physics-dataset hold should be falsely claimed as resolved merely because arithmetic works; no private manuscript work is needed for this packet.

- Publishing unpublished manuscripts, private source IDs or private research data.
- General-purpose arbitrary-code execution or unrestricted public AI endpoint.
- Completing all 23 dependency integrations, all known physics validation, or general Lean/Z3 theorem proving in this first packet.
- Automatically changing the operator's sharing settings, branch protection, external sync configuration, or releasing a package.

## Sources, acceptance and continuity

Start from live [RESUME.md](../RESUME.md), [AGENTS.md](../AGENTS.md), [resumption registry](../state/resumption.json), and the relevant source and tests. The historical evidence revision is `317855da887ab3633848cd7a75910cb3aa693156` (PR #15); the transition PR and any later merged revisions must be resolved live. Read [release acceptance](RELEASE_ACCEPTANCE.md), [result/resource contract](RESULT_RESOURCE_CONTRACT.md), [scientific verification](SCIENTIFIC_VERIFICATION.md), [reference artifact trial](REFERENCE_ARTIFACT_TRIAL.md) and [reproducibility](REPRODUCIBILITY.md).

Run new targeted tests and document all required control/capability checks. Merge only after verified required gates, expected PR head and unchanged reviewed base. Read back merged revision and post-merge CI. If gates fail, retain authorized branch/PR and evidence. No permission is granted by this record.

Maintain public GitHub code, function documentation, state/tasks, state/resumption, developer log, changelog, verification evidence and public Drive checkpoint at each material change. Read live records, not this packet alone. Separate private research. No background synchronization claim.

The definition of done is actual verified computation and evidence for the supported scope, not a document asserting readiness. If any prerequisite cannot be met, checkpoint the real partial result, state HOLD and next verification. Do not invent a successful run, external proof, scientific certification or package release.

## Windows continuation

[Windows control construction](WINDOWS_WORKER_CONSTRUCTION.md) extends C001-C. Run fixed native control probes under the pinned Windows runtime. The versioned developer acceptance record requires Windows arithmetic refusal.

The [Windows AppContainer trial](WINDOWS_APPCONTAINER_TRIAL.md) extends the control evidence. Read its per-control limits and actual CI outcome together with the Job Object receipt before evaluating the integrated worker.

R20 moves the fixed Windows calculation to the pinned CPython interpreter and the same ASC arithmetic module used by the direct examples. Reproduce and interpret the per-run measurements using the [Windows CPython trial guide](WINDOWS_PYTHON_ARITHMETIC.md).

The [structured Windows transport](WINDOWS_STRUCTURED_WORKER.md) extends Phase C001-C with measured I/O and a typed result protocol.

Five bounded rational polynomial operations and eight exact matrix operations have independent mathematical verifiers. Four additional locked symbolic calculus cases exercise the existing trial dependencies. Expose the bounded kernels through a trusted, local versioned interface on the verified supervised platform. Keep unresolved Windows and symbolic production gates explicit.

The versioned local SDK and CLI discover 17 exact developer operations. The Linux worker executes typed scalar, polynomial and matrix requests with per-run OS checks and independent verification. Resolve scoped Windows network enforcement, then evaluate broader Windows worker inputs using the same verified local contract. Keep new symbolic backends in their separate dependency review.

R24 measures TCP and UDP attempts by the fixed Windows arithmetic process. Reproduce the [network trial](WINDOWS_NETWORK_VERIFICATION.md) and read each flow verdict in the native job. On Linux, `python tools/run_worker_examples.py` also records five acknowledged cancellations followed by independently checked fresh calculations, with resource usage and cleanup for both processes.

R25 extends the local catalog to 18 operations. Six rational polynomial and eight matrix operations support direct execution. The new polynomial antiderivative fixes F(0)=0 and verifies the derivative coefficient by coefficient. Run `python tools/run_exact_kernel_examples.py` for the direct examples and `python tools/run_local_math_examples.py` for the host-specific supervised checks. [Polynomial specification](POLYNOMIALS.md)

R26 calibrates the Windows blocking telemetry with a scoped temporary filter and a separate unforced arithmetic run. Read the [operational guide](WINDOWS_NETWORK_CALIBRATION.md) and verify cleanup in the native foundation job.

R27 adds exact general linear systems, bringing the developer catalog to 19 operations. The direct runner covers nine matrix and six polynomial operations. The locked symbolic runner separately compares 128 general-solve cases to SymPy across all supported shapes. [Matrix domains and examples](MATRICES.md)

## R28 deliberately filtered arithmetic worker

R28 measured the confined arithmetic worker under temporary loopback filters. TCP recorded FILTER_ID_5157_VERIFIED and UDP recorded FILTER_ID_5157_VERIFIED.

The fixed addition returned 1/6 with matching broker and worker request hashes. The broker verified temporary filter removal, worker cleanup and audit restoration. The separate R26 unforced TCP and UDP observations retain their hold. General Windows dispatch and untrusted execution remain on hold pending independent isolation verification. Production release requires the existing dependency, scientific acceptance and release gates.

Independently review a bounded Windows developer worker profile with default-deny outbound network policy. Verify the intended host and OS coverage, IPv4 and IPv6, protocol scope, scoped filesystem access, resource limits, cancellation, cleanup and repeatability before considering a separate admission decision. [Native receipt](../evidence/construction_001/windows_filtered_arithmetic.json) · [Windows job](https://github.com/drop0ne/atticus-scientific-computing/actions/runs/47990880152/job/147222563618)

## Supplementary development track

The operator-directed [statistical and stochastic roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md) adds ASC-WP-011A–013A without changing the primary material-interface assignment. See [project maturity](PROJECT_STATUS.md) for the verified R36 scope.
