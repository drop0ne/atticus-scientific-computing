# Architecture — implemented foundation and proposed extensions

## Goals
AI-first, human-compatible, reproducible scientific computation; upstream-first reuse; portable state; independently verifiable results. Begin with a Python orchestration core, not a Python-only project; select best-fit specialist languages and isolate their independently verified environments behind stable language-neutral adapters. No GUI requirement or vendor lock-in.

## Layers
- Discovery: compact versioned capability manifests and typed input/output schemas; search by task, mathematical domain, units, verification status and backend.
- Execution: SDK and CLI first, structured JSON contracts; later optional MCP/HTTP adapters. Explicit allowlist, no arbitrary shell or eval, timeout/resource limits, deterministic seeds where applicable, no implicit external writes/network. The trusted exact worker and fixed native trial profile have scoped measured controls; general native and untrusted admission require separate implementation and verification.
- Mathematical adapters: exact/symbolic algebra and calculus, numerical linear algebra, ODE/PDE, optimization, probability/Bayesian inference, nonlinear dynamics and basins of attraction, tensor calculus, geometry, discrete mathematics and proof systems.
- Verification: domain-specific checks, numerical error and convergence, dimensional and physical checks, empirical reference comparison. Preserve independent results, assumptions, evidence and uncertainty.
- Evidence: immutable inputs and hashes, backend/dependency versions, precision, seeds, applicable regime, output and per-check status; no hidden chat dependency.
- Ingestion: quarantine new scripts, provenance and license review, deduplicate, normalize, test, review, explicitly promote. Code generated during a chat is untrusted until reviewed.
- Continuity: state JSON + source docstrings + tests + Git/PR/CI; generated status summaries. Open project documentation is mirrored to the linked public collection; unpublished research sources and their private mappings remain external and separately authorized.

## Interfaces
A future function descriptor should identify stable ID, revision, purpose, mathematical domain, signature/schema, units, assumptions, range, errors, backend/version, license/provenance, tests, example and trust state. A result envelope should retain input identity, method, output, precision, limitations, checks and evidence. Define schemas before implementing dispatch. Never expose private data through a public capability catalog.

## Decisions
ADR-001: Python-first, backend-neutral, headless core (proposed).
ADR-002: Git is authoritative for implementation; documentation follows immutable revisions.
ADR-003: experimental and established reference models remain separate. A conflicting hypothesis may be evaluated and explicitly classified; it must not be certified as established physics.
ADR-004: Apache-2.0 project; dependency approval is component-specific. No upstream code copied in this foundation.
ADR-005: Best-fit languages with independent profiles and a language-neutral execution contract; see [BACKEND_CONTRACT.md](BACKEND_CONTRACT.md).

## ADR-006 — Linux-first foundation-to-multiphysics direction (adopted 2026-12-08)

Primary Linux, preferred Debian deployment target subject to separate native verification, Ubuntu CI and independently maintained Windows compatibility. Linux scientific advancement is independent of Windows admission while all applicable platform and production gates remain intact. The [scientific roadmap](SCIENTIFIC_ROADMAP.md) sequences exact and numerical foundations, time evolution, heat diffusion, spatial PDE/finite elements and coupled multiphysics. Use established solvers with reviewed native dependencies. Preserve the narrow exact worker and develop separate bounded simulation profiles and artifact-backed spatiotemporal field results. COMSOL-class functionality is a long-term ambition, not present equivalence.

## ADR-007 — Supplementary statistical sciences and synthetic application (2026-12-08)

Reuse exact/numerical/array, verification and evidence services. Separate general statistical primitives, statistical models, licensed parameter data and domain adapters. [Statistical roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md) is planned, not callable. Private fictional universes and identifiable data remain outside public infrastructure. [Current maturity](PROJECT_STATUS.md).
