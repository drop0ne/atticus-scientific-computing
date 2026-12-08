# Scientific verification specification — proposed

ASC cannot guarantee universal physical consistency or establish that a theory is true. The Standard Model covers electromagnetic, weak and strong interactions, not gravitation. Use independently maintained, applicable reference models (classical mechanics, special/general relativity, quantum mechanics and field theory, electromagnetism, thermodynamics, statistical mechanics, particle physics and measured constraints). Source candidate references: Particle Data Group (https://pdg.lbl.gov/), NIST CODATA (https://physics.nist.gov/cuu/Constants/). Pin actual reference editions and data provenance during implementation.

## Required evidence per applicable check
Stable check ID/version, target quantity/equation, mathematical assumptions, reference and edition, applicable regime and bounds, expected and observed value, units and uncertainty, tolerance rationale, method/backend/version, numerical precision, result, reproducibility instructions and limitations. Missing assumptions or reference coverage are not passes.

## Independent dimensions
- Mathematical: domain, definedness, identities, proof or counterexample, constraints.
- Numerical: precision, error bounds, convergence, conditioning, independent cross-check.
- Physical: dimensions, symmetries, relevant conservation laws, causality and limiting regimes. Do not apply a law outside its domain.
- Empirical: explicit measurements, uncertainties, validity ranges and experimental tests; not inferred from successful computation.

Statuses: PASS, FAIL, UNKNOWN, NOT_APPLICABLE, NOT_RUN. Record each dimension separately; do not aggregate UNKNOWN into PASS. Report conflict magnitude and source; experimental theories may be assessed without promotion. Formal proofs are conditional on formalization and axioms, and numerical agreement is not a proof.

## Initial benchmark backlog

The [trusted Linux research reuse benchmark](RESEARCH_REUSE_BENCHMARK.md) records exact polynomial, affine-system and scalar workflow checks, their error controls, and measured verification costs. Its measurements apply to the specified dimensionless fixtures.
Exact algebra identity and counterexample; analytic derivative/integral cross-check; ODE convergence and energy conservation where applicable; unit mismatch rejection; Newtonian limit of a specified relativistic model; reproducibility under pinned dependencies. These are proposed test cases, not executed results. Avoid any claim that the foundation is physics-certified.

## Implemented scalar evidence prototype
The [capability and evidence contract](CAPABILITY_EVIDENCE_CONTRACT.md) now provides strict check-record validation and exact scalar comparison consistency for synthetic fixtures. All four dimensions retain separate statuses; reference and evidence identities are required for PASS/FAIL. This is not proof of source authenticity, unit compatibility, valid model applicability, or scientific execution. Full proof/model-specific and reference-dataset verification remain open.

## Finite refinement and dimensional consistency prototypes
See [REFINEMENT_DIMENSION_CONTRACT.md](REFINEMENT_DIMENSION_CONTRACT.md) for finite reference-error contraction on supplied samples and dimensional homogeneity on structured sums of products. Both are explicitly synthetic, bounded checks. Finite contraction does not prove asymptotic convergence; equal declared dimensions do not establish physical validity. No actual reference dataset or backend is approved. Proof/counterexample evidence, non-scalar verification, source authentication, unit conversion and full numerical error analysis remain open.

## Finite propositional proof and counterexample prototype
See [FORMAL_VERIFICATION_CONTRACT.md](FORMAL_VERIFICATION_CONTRACT.md). The bounded Boolean checker exhausts all assignments of a validated formalization and verifies optional counterexamples. It separates nonvacuous entailment from inconsistent premises and retains exact formalization identity. This establishes only the result in the specified finite Boolean fragment, not correspondence to a manuscript or authenticated external proof. Lean/Z3 integration and reference datasets remain open.

## Reviewed physical reference observations
[REFERENCE_DATA.md](REFERENCE_DATA.md) records source editions and ten independently normalized facts from the revised SI and CODATA 2022, plus PDG 2026 source selection. First-observed CODATA and PDG artifact hashes and scoped rechecks are recorded; source authentication, BIPM raw artifact and production dataset approval remain open. Preserve exact definitions, reported standard uncertainties and model applicability separately; full-table rights, covariance, unit and provenance verification remain open.

## Affine uncertainty and covariance prototype
[UNCERTAINTY_CONTRACT.md](UNCERTAINTY_CONTRACT.md) implements exact synthetic affine variance checks, including full symmetric PSD matrix and diagonal validation. Missing covariance remains UNKNOWN; no independence is inferred. Nonlinear propagation, uncertainty-data authentication, actual model verification and production integration remain open.

## R33 exact certificates and numerical evidence

The general solver can return a normalized left-nullspace witness. Independent dot products certify the contradiction at the original equations. The locked SymPy trial also checks the witnesses for all 43 inconsistent cases in its 128-system corpus. Definite polynomial integrals use exact rational arithmetic with a separate denominator-clearing check, including manufactured translated powers of every supported degree. [Matrix functions](MATRICES.md) · [Polynomial functions](POLYNOMIALS.md)

For the fixed binary64 trial, report native execution, the residual on the represented inputs, a condition estimate and forward error against an analytic answer separately. A successful native call may receive `ILL_CONDITIONED` or `RESIDUAL` and no accepted vector. Physical and empirical checks are inapplicable to these synthetic systems. [Numerical trial](NUMERICAL_F1_TRIAL.md)


## Fixed R34 numerical evidence

The scaled dense trial checks error against both the original rational system and the actual binary64 inputs. Exact residuals, forward error and infinity-norm conditioning have distinct meanings. An explicit ill-conditioned case passes the backward-error criterion with a unit forward error. Adaptive trajectory checks compare each numerical observation with a separate 80-digit exponential reference, instrument local solver work, and test independent global error ceilings. Sparse matrix-vector products use exact integer finite differences as their reference. The three studies are dimensionless. Mathematical evidence and observed numerical error are recorded, and physical and empirical checks are NOT_APPLICABLE. Offline replay leaves process authenticity UNKNOWN. [Cycle guide and reproduction](NUMERICAL_CYCLE.md) · [Dense verification](SCALED_DENSE_TRIAL.md) · [Time evolution](TIME_EVOLUTION_TRIAL.md) · [Spatial operator](SPARSE_STENCIL_TRIAL.md)


## Fixed physical heat benchmark

The six histories in ASC-SCI-S1 distinguish continuum discretization error, temporal error against the semi-discrete operator, the fully discrete field, and dimensional heat balance. Independent replay checks each boundary heat separately and reconstructs internal energy from every saved field. A physical apparatus has not supplied measurements for empirical comparison. [Verified model, bounds and reproduction](HEAT_ROD_BENCHMARK.md)

## R36 and statistical verification extension

R36 verifies both an asymmetric rod with signed end powers and a 2D plate with four edge balances and independent spatial/temporal references. See [project maturity](PROJECT_STATUS.md), [rod](ASYMMETRIC_ROD_BENCHMARK.md) and [plate](HEAT_PLATE_BENCHMARK.md). Statistical verification planned in [ASC-SCI-STAT-ROADMAP-001](STATISTICAL_BEHAVIORAL_ROADMAP.md) adds preregistered distribution/moment error budgets, reproducible streams, covariance diagnostics, identifiability, measurement invariance and model validation, separate from empirical evidence and execution authenticity. No new statistical validation is claimed.
