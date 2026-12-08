# ASC statistical sciences and synthetic behavioral simulation roadmap

**ASC-SCI-STAT-ROADMAP-001 — operator-directed additional objective, 2026-12-08.** Registration ASC-REG-20261208-STAT-001; baseline R36, c112cca94febf7439472dac9f30e4cdeadbd1b1c. Planning only. See [machine-readable roadmap](../state/statistical_roadmap.json) and [project maturity](PROJECT_STATUS.md).

## Independent development track

Keep ASC-WP-005A / ASC-SCI-S2 (two-material interface conduction) primary. FEM staging, independent Debian-kernel qualification and the Windows peer lab retain their separate holds. Add:
- ASC-DEV-011 / ASC-WP-011A: Probability, statistical and stochastic mathematical foundations — READY.
- ASC-DEV-012 / ASC-WP-012A: Psychometrics, measurement and empirical parameter governance — BLOCKED.
- ASC-DEV-013 / ASC-WP-013A: Synthetic personality and behavioral simulation adapter — BLOCKED.

011A first delivers a bounded statistical slice; 012A then uses the applicable accepted slice for synthetic measurement; 013A uses accepted statistical and measurement slices. Advance remaining domains incrementally, not as an all-or-nothing prerequisite. When transitioning packets, explicitly record which bounded acceptance scope is complete and preserve all unfinished work in the roadmap. Data-source discovery and rights review may proceed independently. General native dispatch and production approval are not prerequisites for fixed reviewed synthetic fixtures; no execution permission follows from a roadmap entry.

## R36 overlap and gaps

| ID | Existing state and domain | Required work |
| --- | --- | --- |
| STAT-01 | PARTIAL_REUSE: Vectors, matrices, tensors, linear transformations | Named statistical axes, contractions, decompositions and transformations; version expanded contracts |
| STAT-02 | PARTIAL_REUSE: Covariance/correlation, estimation, validation, regularization and decomposition | Sample/population/weighted estimates, explicit missingness, zero variance, PSD tolerance and explicit repair |
| STAT-03 | PLANNED: Univariate/multivariate distributions, conditional probability, Bayes, empirical marginals, inverse transforms | Typed supports, likelihood, log-space, CDF/quantile, conditional distributions, conjugate Bayes |
| STAT-04 | PLANNED: Monte Carlo, reproducible sampling, uncertainty propagation and sensitivity | Explicit generator, seed, stream and state-restoration semantics; estimators and error budgets |
| STAT-05 | PLANNED: Gaussian, Student-t and vine copulas; joint distributions and tail dependence | Bivariate then multivariate/pair-copula methods; distinguish latent and observed dependence |
| STAT-06 | PARTIAL_REUSE: Markov processes, SDEs, Ornstein-Uhlenbeck and longitudinal dynamics | Finite transition kernels, exact scalar OU transition, then bounded SDE integration |
| STAT-07 | PLANNED: Circular statistics, circumplex and weighted directed multidimensional graphs | Circular means/resultants; typed ordered graph edges, separate channels/time/unknown semantics |
| STAT-08 | PLANNED: PCA, latent/hierarchical models, EFA/CFA, SEM and multilevel regression | Identification, rotation, score uncertainty, fit, invariance, parameter estimation |
| STAT-09 | PLANNED: Classical psychometrics, IRT, missing data and planned missingness | Versioned instruments, scoring, reliability, ordinal models, missingness masks, uncertainty |
| STAT-10 | PLANNED: Empirical parameters, validation, uncertainty and estimation | Version/hash/rights, construct, population, weights, uncertainty, lineage and applicability |
| STAT-11 | PLANNED: Utility, competing objectives, agent-based and discrete-event simulation | Declared synthetic utility, event ordering, state kernels and bounded workload |
| STAT-12 | PLANNED: Synthetic personality and relationship evolution | T/F/V/H/S/C/G/B interfaces; authored constraints, context and nonreciprocal relationships |

[Exact affine covariance](UNCERTAINTY_CONTRACT.md) validates a supplied rational matrix (at most eight quantities), symmetry, diagonal consistency and PSD including singular matrices; missing covariance stays UNKNOWN. It does not estimate distributions or covariance, assume independence or repair matrices. [Binary64 arrays](../asc/numerical_arrays.py) support named row-major axes (up to three, each at most 64, at most 4,096 elements), a limited axis vocabulary and canonical binding. Extend only via versioned contracts or bounded chunks. [Dense, sparse and ODE trials](NUMERICAL_CYCLE.md) provide reusable numerical patterns, not admitted general statistical execution. PyMC and NetworkX are existing candidates; no production capability is registered.

## First mathematical trial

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

**Current verification:** repository-level audit at R36; no new statistical solver, dependency, dataset or behavioral model executed or validated.
