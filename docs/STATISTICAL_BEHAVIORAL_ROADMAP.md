# ASC statistical sciences and synthetic behavioral simulation roadmap

## R45 accepted with findings · December 15, 2026

[Exact factorization and X44](INTEGRATED_RESEARCH.md) are accepted in separate registered developer event scopes at [`f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa`](https://github.com/drop0ne/atticus-scientific-computing/commit/f86b8686ee2df99c9619a4dbd29aeaf02a2b64fa). [Scientific acceptance](R45_ACCEPTANCE.md) records the independent review limits. The Manager accepted R46-A03 candidate evidence with findings and withheld integrated acceptance on main at 7520887. [R46-A04 candidate review](R46_INTEGRATION.md) is pending. All nine holds remain in force.

## Earlier R44 scope

Direct simultaneous conditioning of trusted dimensionless synthetic Gaussian and Student-t laws with five or six coordinates, two or three distinct named observations and two to four retained coordinates. Restoration covers detached terminals only. [Scope and limits](R44_ACCEPTANCE.md) · [Qualification](R44_QUALIFICATION.md)

[Accepted R43 scope](R43_ACCEPTANCE.md) · R43 covers direct conditioning of trusted dimensionless Gaussian and Student-t laws in three or four dimensions on exactly two named coordinates. Developer capture only. STAT-03 remains partial.

[R42 acceptance](R42_ACCEPTANCE.md) covers optional provenance for registered synthetic scalar updates. STAT-03 remains partial. Block conditioning requires separate qualification under the [next packet](NEXT_CONSTRUCTION_PACKET.md). The primary thermal milestone and all execution holds remain unchanged.

**ASC-SCI-STAT-ROADMAP-001.** The operator registered this additional objective at R36 on 2026-12-08. R37 supplied the first bounded results. R38 extended the fixed evidence to three bivariate Gaussian dependence cases, and R39 measured three Student-t scatter cases with independently replayed tails and generator states. Primary physical development remains ASC-WP-005A / ASC-SCI-S2. [Machine-readable roadmap](../state/statistical_roadmap.json) · [Project maturity](PROJECT_STATUS.md)

## Measured R37 slices

| Packet | Fixed evidence | Remaining scope |
| --- | --- | --- |
| 011A, statistical foundations | A known covariance/PSD fixture, weighted and missing observations, zero-variance correlation, 512 retained Philox sample pairs and restart, finite Markov matrix powers and scalar Ornstein–Uhlenbeck conditional moments. The two empirical CDF errors were 0.03309 or less for X and 0.04415 or less for Y against the 0.08411 bound. | Multivariate dependence models, additional distributions, inference, circular data, graph processes and wider stochastic trajectories. |
| 012A, synthetic measurement | Two fictional keyed scales, reason-coded missingness, four training rows and four held-out rows. The independent reference recovers the constructed covariance's leading direction and checks the score or unavailable result for each held-out row. | Broader measurement models, reliability, construct validity, measurement invariance, instrument rights and population-dependent parameters. |
| 013A, synthetic adapter | Two authored entities use eight bound draws over four synchronous ticks, a directed edge and a mid-run restart. Replay checks each probability, event and resumed state. | General framework for agents or interactions, empirically parameterized behavior and inference about real people. |

The downstream fixtures consume only the explicitly accepted predecessor slices. The complete producer records the parent statistics revision and receipt, selected sample chunk and derivation revision. All public inputs to 012A and 013A are synthetic. Wider 011A, 012A and 013A objectives stay open. [Native statistical trial](STATISTICAL_FOUNDATIONS.md) · [Measurement and directed simulation](SYNTHETIC_MEASUREMENT_TRIAL.md) · [Complete cycle manifest](../evidence/interface_statistics_001/manifest.json)

## Measured R38 Gaussian dependence

ASC-WP-011A completed three synthetic Gaussian copula cases with latent correlation −0.75, 0 and +0.75. Each retained 512 source pairs and paired uniform/exponential marginal outputs. Independent replay recovered the original streams and restart, assessed both margins, and checked the joint median quadrant and disjoint-pair concordance against analytic references. Twelve simultaneous checks used a preregistered family error budget of 0.01. The R37 synthetic measurement transitions still consume their exact original source and derived receipts. [Copula method and measurements](GAUSSIAN_COPULA.md) · [R38 archive](../evidence/nonseparable_copula_001/manifest.json) · [R37 transitions](../state/resumption.json)

## Measured R39 Student-t dependence

The Student-t trial retained 6,912 pairs across 18 restored Philox shards. All 25 registered family comparisons passed. The zero-scatter same-tail count was 92. Its preregistered counterfactual threshold was 71. Degrees of freedom were fixed at two, where latent variance is infinite. Return control to the operator after exact-revision hosted verification and published archive readback. [Methods](STUDENT_T_COPULA.md) · [Independent family replay](../evidence/r39_verification/student_family.json)

## R40 multivariate distributions and conditioning

Four synthetic Gaussian and Student-t laws produced 6,144 original rows across 32 independently replayed shards. All 64 preregistered comparisons passed. Each conditional case retains the original coordinate order, checked scatter, degrees of freedom and covariance definition. The bounded synthetic downstream example uses independently verified rows for ordinal scoring and replay of a directed simulation. Its evidence applies to the registered toy cases. [Preregistration and methods](../docs/ELLIPTICAL_CONDITIONING_CONTRACT.md) · [Observed family and downstream checks](../evidence/r40_verification/local.json)

## R36 overlap and gaps

| ID | Existing state and domain | Required work |
| --- | --- | --- |
| STAT-01 | PARTIAL_REUSE: Vectors, matrices, tensors, linear transformations | Named statistical axes, contractions, decompositions and transformations; version expanded contracts |
| STAT-02 | PARTIAL_REUSE: Covariance/correlation, estimation, validation, regularization and decomposition | Sample/population/weighted estimates, explicit missingness, zero variance, PSD tolerance and explicit repair |
| STAT-03 | PLANNED: Univariate/multivariate distributions, conditional probability, Bayes, empirical marginals, inverse transforms | Typed supports, likelihood, log-space, CDF/quantile, conditional distributions, conjugate Bayes |
| STAT-04 | PLANNED: Monte Carlo, reproducible sampling, uncertainty propagation and sensitivity | Explicit generator, seed, stream and state-restoration semantics; estimators and error budgets |
| STAT-05 | Three fixed Gaussian and three Student-t scatter cases, paired replay and 18 Student-t shard restorations | Vine copulas, additional degrees of freedom, fitted parameters and empirical acceptance |
| STAT-06 | PARTIAL_REUSE: Markov processes, SDEs, Ornstein-Uhlenbeck and longitudinal dynamics | Finite transition kernels, exact scalar OU transition, then bounded SDE integration |
| STAT-07 | PLANNED: Circular statistics, circumplex and weighted directed multidimensional graphs | Circular means/resultants; typed ordered graph edges, separate channels/time/unknown semantics |
| STAT-08 | PLANNED: PCA, latent/hierarchical models, EFA/CFA, SEM and multilevel regression | Identification, rotation, score uncertainty, fit, invariance, parameter estimation |
| STAT-09 | PLANNED: Classical psychometrics, IRT, missing data and planned missingness | Versioned instruments, scoring, reliability, ordinal models, missingness masks, uncertainty |
| STAT-10 | PLANNED: Empirical parameters, validation, uncertainty and estimation | Version/hash/rights, construct, population, weights, uncertainty, lineage and applicability |
| STAT-11 | PLANNED: Utility, competing objectives, agent-based and discrete-event simulation | Declared synthetic utility, event ordering, state kernels and bounded workload |
| STAT-12 | PLANNED: Synthetic personality and relationship evolution | T/F/V/H/S/C/G/B interfaces; authored constraints, context and nonreciprocal relationships |

[Exact affine covariance](UNCERTAINTY_CONTRACT.md) validates a supplied rational matrix (at most eight quantities), symmetry, diagonal consistency and PSD including singular matrices; missing covariance stays UNKNOWN. It does not estimate distributions or covariance, assume independence or repair matrices. [Binary64 arrays](../asc/numerical_arrays.py) support named row-major axes (up to three, each at most 64, at most 4,096 elements), a limited axis vocabulary and canonical binding. Extend only via versioned contracts or bounded chunks. [Dense, sparse and ODE trials](NUMERICAL_CYCLE.md) provide reusable numerical patterns, not admitted general statistical execution. PyMC and NetworkX are existing candidates; no production capability is registered.

## Original first mathematical trial specification

Preregister inputs, exact seeds, sample counts, statistical confidence/error budgets, multiplicity policy and acceptance thresholds before solving. Reuse the current pinned NumPy/SciPy preparation and fixed native supervisor where applicable. Do not accept arbitrary input through its fixed fixture interface.

1. Small exact and binary64 sample covariance fixtures: explicit population/sample denominator and weights; exact oracle; rank-deficient PSD and indefinite matrices; constant variable correlation is undefined, not zero. If regularization is explicitly requested, preserve original/repaired matrices, algorithm and perturbation. Do not silently repair evidence.
2. Seeded univariate/multivariate draws: compare actual sample statistics with analytic references using prespecified statistical tests, not exact sample-moment equality. Version generator, bit-generator state, stream allocation and ordering; test checkpoint restart. Keep raw bounded samples or lossless chunks. Independent stream IDs alone do not prove independence.
3. Finite Markov chains: exact matrix-power references and absorbing/zero-probability controls. Scalar OU with kappa > 0, sigma >= 0: exact transition mean mu+(x-mu)exp(-kappa*dt), variance sigma^2*(1-exp(-2*kappa*dt))/(2*kappa); zero-time/zero-noise and invalid parameters. Add SDE integration only with appropriate strong/weak error checks.

Subsequent slices: Gaussian/t/vine copulas with explicit marginals and separate latent/observed dependence (Student-t shape is not covariance; finite covariance requires df>2); circular and graph operators; statistical inference; psychometric and hierarchical models. Separate planned missing masks from assumptions of MCAR/MAR/MNAR. Check PCA/factor sign, rotation and identification; validate IRT/SEM fit, invariance, uncertainty and held-out performance. Prefer reviewed upstream methods over duplicating algorithms.

## Domain adapter and boundaries

Represent T persistent traits, F facets, V motives/values, H developmental events, S(t) temporary state, C(t) context, G(t) directed relationship graph and B(t) probabilistic behavior. Use independently versioned layers with typed axes, scales, missingness, parameters and source evidence. G retains ordered source/target IDs and independent attachment, trust, affection, respect and conflict channels; absent is distinct from unknown. Public/private context and professed principles versus fictional conduct remain distinct fields. Allow fully sampled and partially fixed authored profiles; do not force every trait to serve a narrative purpose.

Use an explicit state kernel, normalized conditional behavior distribution and deterministic event ordering, with separately versioned H/G updates. These interfaces are engineering proposals, not psychological laws. Keep Big Five, HEXACO, IPIP and SAPA construct/instrument definitions separate. MBTI preferences and Jungian interpretation are optional narrative layers, not equivalent empirical trait scores. Uncommon or contradictory fictional profiles need not be regularized into stereotypes. No clinical diagnosis, identifiable-person profiling, individual risk scoring, exploitability scoring or targeted manipulation.

## Evidence, datasets and upstream software

Classify each parameter as EMPIRICALLY_VALIDATED_PARAMETER; PUBLISHED_THEORETICAL_RELATIONSHIP; ENGINEERING_ASSUMPTION; SYNTHETIC_EXPERIMENTAL_PARAMETER; AUTHOR_DEFINED_CONSTRAINT; UNRESOLVED_OR_UNAVAILABLE. Require construct/measurement definitions, instrument/version, population, item/scoring keys, scale, source/artifact hash, uncertainty, sampling weights and applicability, transformation record, rights and validation. Do not invent cross-domain coefficients or imply association is causation. Unknown remains explicit. Synthetic assumptions and authored constraints cannot become empirical parameters without a separately verified evidence transition.

Candidate research resources: International Personality Item Pool (IPIP); IPIP-NEO; SAPA Project; HEXACO; European Social Survey; Whole Trait Theory; Cognitive-Affective Personality System; Interpersonal Circumplex; Relationship-specific attachment; Schwartz Theory of Basic Human Values; DIAMONDS; CAPTION; Contemporary dimensional personality research; Big Five; Myers-Briggs preferences and Jungian narrative interpretation. Identify exact artifacts, instruments, population, access and use/redistribution rights before acquisition or use. Public item permissions do not imply respondent-data rights; instrument and dataset rights differ. No candidate is admitted by this plan. No private interviews, unpublished manuscripts, personal histories, sensitive records, identifying profiles or private locators enter public repositories or archives.

Candidate libraries: NumPy; SciPy; SymPy; pandas; statsmodels; scikit-learn; NetworkX; PyMC; Mesa; pyvinecopulib and other copula candidates; psychometric and SEM candidates; SimPy; R psych; R lavaan; R mirt. Existing candidate entries and locked fixed trials remain unchanged; newly identified candidates are screening records here, not additions to the previously complete reviewed upstream inventory. Before trial adoption establish immutable source/release, license and notices, maintenance, compatible runtime, complete dependency lock, artifact provenance, native boundary and independent accuracy evidence. R reference environments are optional and separately pinned. Preserve portable JSON/CSV and existing approved formats; larger artifacts need explicit quotas and source binding.

## Verification and completion

Use unit, integration, regression, property-based and deliberate falsification tests; covariance/PSD, normalized distributions, seeded execution, stability and edge cases, independent references, missing/unsupported parameters, directed asymmetry, checkpoint/restart, licensing and evidence review. Separate empirical model validity from numerical correctness. Preserve tests, failures, source hashes, resource metrics and applicable PASS/FAIL/UNKNOWN/NOT_RUN/NOT_APPLICABLE statuses. Expose only explicitly accepted operations through versioned ASC discovery/execution; do not populate the production registry from proposals. Maintain existing docs, changelog, task records, developer log and public checkpoints. General native, production, dependency, reference-data and untrusted-execution holds remain in force.

The [R37 first statistical gate](../evidence/statistics_gate_001/manifest.json) and [complete Linux cycle](../evidence/interface_statistics_001/manifest.json) record the measured scope, exact inputs, hashes and verifiers. Use the published milestone checkpoint and GitHub for submitted and merged CI outcomes. Empirical calibration and external datasets require separate rights, provenance, applicability and verification.
