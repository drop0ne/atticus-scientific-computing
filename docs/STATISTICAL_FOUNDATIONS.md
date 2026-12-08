# Fixed statistical foundations trial

The `statistics` selector evaluates a dimensionless constructed dataset and one specified probability model. It returns the five covariance estimates, the actual paired sample stream, finite transition matrices and scalar OU transition moments. Empirical data, fitted parameters and estimators of human traits are outside this fixture. The [registration](../trials/statistical_foundations_v1.json) fixes the data, models, seed, checkpoint, tests and tolerances. Its SHA-256 is `dc46ad60d686ff65140ca27ee14d8a3d57329c370928464bd8c23e519e529b8f`.

## Exact covariance and undefined correlation

Rows contain a, b, 2a+1 and the constant 4. Every estimate omits the row with an explicit missing value. Unweighted estimates retain all five complete rows. Weighted estimates retain four complete rows of positive weight. The missingness rule specifies a computation only. It makes no assumption about why data are missing.

| Estimate | Denominator used after row selection |
| --- | ---: |
| Population | 5 |
| Sample | 4 |
| Frequency-weighted population | 7 |
| Frequency-weighted sample | 6 |
| Reliability-weighted sample | 34/7 |

For observations xᵢ, selected weights wᵢ and total W, the producer computes the weighted mean and the matrix of weighted centered products. Frequency weights count replicated observations. Reliability weights use denominator W−Σwᵢ²/W. The independent calculation instead subtracts Wμμᵀ from the exact sum of raw outer products, using rational arithmetic. It retains the signed square of each defined Pearson correlation as an exact rational, so even an irrational correlation has an exact representation. For the constant column, every corresponding correlation is undefined and encoded as null. [NumPy's weighted covariance conventions](https://numpy.org/doc/stable/reference/generated/numpy.cov.html)

The verifier applies the existing rational Schur-complement PSD test to all five covariance matrices. The standalone numerical eigenvalue controls include a rank-one matrix and a 3×3 matrix with spectrum (−0.5, 1.75, 1.75). Each records the original matrix digest and `repair=NONE`. The binary64 eigenvalue tolerance is 1e−12 times max(1, the largest absolute eigenvalue). Exact arithmetic decides the reference classification. [Affine uncertainty contract](UNCERTAINTY_CONTRACT.md)

## Paired sampling and replay

The ideal model draws independent unit uniforms U and V, then forms X=U and Y=(U+V)/2. The resulting coordinates have positive covariance. The actual NumPy 2.5.5 Generator uses Philox4x64-10 with an explicit 128-bit key. Its low 64-bit word is root seed 20261208 and its high word is the one-level stream address 11. The counter begins at zero. The producer consumes two consecutive binary64 uniforms per row. This direct key mapping defines the fixture's stream selection. Statistical independence of real observations is never inferred from a seed or address. [Philox direct key and counter](https://numpy.org/doc/stable/reference/random/bit_generators/philox.html) · [NumPy stream compatibility](https://numpy.org/doc/stable/reference/random/compatibility.html)

The result carries all 512 pairs in eight digested [draw, variable] arrays of shape [64,2]. At row 257 the generator has consumed two of the four buffered words. Save the counter, key, four-word buffer, buffer position and NumPy's uint32 cache fields. A second generator restores these from a JSON round trip, reproduces the suffix element for element and reaches the same final state. The verifier independently computes every Philox block with integer products and ten rounds, using the published zero-key/counter known-answer vector. It reproduces NumPy's top-53-bit conversion, reconstructs all sample pairs, checks their order and recomputes the suffix digest. Mutating and rehashing a chunk therefore fails even when its moments are preserved. [Random123 known-answer vectors](https://github.com/DEShawResearch/random123/blob/main/tests/kat_vectors)

Both means are 1/2. The variances of X and Y and their covariance are 1/12, 1/24 and 1/24. For Y the ideal CDF is 2y² on [0,1/2] and 1−2(1−y)² on [1/2,1]. The inverse uses the corresponding square roots and extends to the closed support endpoints. For each marginal compare the analytic CDF and quantile to independently calculated tabulations. Verify empirical CDFs and inverse empirical quantiles directly from the sorted returned samples. An empirical probability of zero selects the minimum observed order statistic under this convention.

Under the ideal iid row model, a Bonferroni allocation of 0.01 across seven tests gives ε=√(log(2×7/0.01)/(2×512))=0.08410970. Two Dvoretzky–Kiefer–Wolfowitz checks compare the entire empirical marginal CDFs to their respective ideal laws. Five Hoeffding checks compare sample expectations to theoretical values. The widths of the corresponding bounded variables X, Y, (X−1/2)², (Y−1/2)² and (X−1/2)(Y−1/2) are bounded by 1, 1, 1/4, 1/4 and 1/2. Each absolute error must be at most its width times ε. The means in the centered quantities are the known model means. Dependence between tests is allowed by the union bound. These probability statements apply to the ideal sampling model. Exact stream identity is a separate deterministic check on this particular seed.

## Transition operators

The Markov case uses three ordered states, with one absorbing state and fixed zero-probability transitions. NumPy forms P⁰, P¹, P², P⁵ and P¹⁶. The independent verifier propagates each initial unit distribution by repeated rational one-step multiplication. All resulting dyadic probabilities on these powers are exactly representable. A negative entry or an unnormalized input row triggers rejection before computation.

For dx=κ(μ−x)dt+σdW at fixed x, the conditional mean is μ+(x−μ)e^(−κdt), and variance is σ²(1−e^(−2κdt))/(2κ). The numerical routine uses expm1 for small time. A 65-digit decimal verifier evaluates the exponential directly. The fixture covers zero time, 1e−12, 0.5 and 4 time units at σ=0.5 and also 0.5 time units at σ=0. Zero time requires identity; vanishing noise requires zero conditional variance. Invalid κ, σ and time values are rejected. The result represents a normal transition through its first two moments, including point masses in the deterministic limits. This slice does not implement an SDE trajectory sampler.

## Interface and limitations

| Function | Inputs, output and checks |
| --- | --- |
| `statistical_array`, `unpack_statistical` | Encode and validate `ASC-STAT-F64-1` dimensionless row-major binary64 arrays on ordered draw, variable, covariable, from_state or to_state axes. Reuse the three-axis, 64-per-axis, 4096-element bounds. The earlier algebraic and SI schemas keep their own vocabularies. |
| `covariance` | At most 64 rows, 1–8 dimensionless variables, finite nonnegative weights, explicit nulls and one of five named estimators. Returns contributing rows, denominator, means, covariance and null-aware correlations. Insufficient positive weight or undefined sample denominator rejects the estimate. Fixed binary64 arithmetic assumes representable products. |
| `law` | X or Y, a finite grid value or inverse probability in [0,1]. Returns the scalar analytic CDF or inverse. |
| `markov_power` | Finite square row-stochastic binary64 matrix of order 1–8 and an integer power 0–64. Returns a versioned from-state/to-state array by matrix exponentiation. Rejects invalid rows rather than renormalizing them. |
| `ou_transition` | Finite scalar x₀, μ, κ>0, σ≥0 and dt≥0 in the fixture's dimensionless time/value convention. Returns explicit dt, σ, conditional mean and variance. Numerical precision and limits apply to the reviewed input range. |
| `run`, `verify` | Execute the hashed fixed registration or verify its complete result. The default binary64 comparison uses 2e−13 absolute and relative tolerance. Tiny-time OU variance has absolute tolerance 1e−26. Stream/array digests, realized draws, restart, exact Markov probabilities and degenerate zeros have strict comparisons. Separate envelope replay checks runtime control observations, library versions and producer bindings. Offline execution authenticity remains UNKNOWN. |

The 012A measurement packet may build a small, synthetic keyed scoring and missing-mask fixture once the statistical gate is recorded. A 013A adapter can consume an accepted measurement slice and identify its synthetic transition parameters. Copulas, inference, circular and graph processes, latent models and empirical calibration require subsequent independent work. [Statistical roadmap](STATISTICAL_BEHAVIORAL_ROADMAP.md)

## First confined run

At public producer `3a8470ddcd075fcfcaab765726355658a585b4f8`, the Debian 13.7 userland run returned 29,010 bytes of scientific data within the 65,536-byte stdout limit. Peak RSS was 40,370,176 bytes. Independent replay regenerated all 512 pairs and the state after row 257. The empirical CDF errors for X and Y were 0.03308133 and 0.04414314 against 0.08410970. The observed means were 0.51575727 and 0.50930221. The centered cross moment was 0.04389082 against the model value 1/24. This run advanced the bounded synthetic measurement prerequisite. [Original receipt](../evidence/statistics_gate_001/statistics.json) · [Byte counts, hashes and revisions](../evidence/statistics_gate_001/manifest.json)

## Reproduction

Use the prepared Linux interpreter and the original producer revision to run `tools/run_native_science.py --operation statistics --python /path/to/venv/bin/python --output /new/path/statistics.json`. Verify its envelope using `tools/run_native_science.py --verify /new/path/statistics.json --revision <producer-commit>`. To replay the mathematics alone, extract the envelope's `result` object as compact JSON and run `python -I -B tools/verify_statistical_foundations.py result.json`. The full cycle also verifies dependency preparation and captures. [Cycle procedure](NUMERICAL_CYCLE.md) · [Producer](../trials/statistical_foundations.py) · [Independent verifier](../tools/verify_statistical_foundations.py)
