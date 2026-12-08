# Fixed Gaussian copula with signed dependence

The benchmark constructs paired variables with prescribed marginal distributions and three different dependence structures. X is uniform on [−2, 2]; Y is exponential with rate 1. Both are dimensionless. The parameter ρ is the correlation of the latent normal pair. The marginal transformations are nonlinear, so the Pearson correlation of the published X and Y generally differs from ρ. The three fixed cases use ρ = −0.75, 0 and +0.75. Each has its own Philox stream and 512 pairs. Under the specified continuous probability law, ρ = 0 gives independence. The [registration](https://github.com/drop0ne/atticus-scientific-computing/commit/de632dbe76084727f8ce64d6f41364cc8faa26b7) fixed the transformations, generator identities, sample sizes, checkpoint and acceptance budget before numerical execution. [Machine-readable fixture](../trials/gaussian_copula_v1.json)

## Generation and restart

Each row consumes exactly two source uniforms U and V from NumPy's Philox4x64-10 binary64 stream. The key is `20261208 + (spawn_word << 64)`, with spawn words 381, 382 and 383 for the negative, independent and positive cases. This explicitly maps the two words to the Philox key. The initial counter is zero. The recorded uniform values equal the top 53 bits of each corresponding 64-bit word divided by 2⁵³.

Let R = √[−2 ln(1−U)] and θ = 2πV. The Box–Muller pair is Z₀ = R cos θ and Z₁ = R sin θ. Under independent ideal input uniforms, Z₀ and Z₁ are independent standard normals. The construction uses A = Z₀ and B = ρZ₀ + √(1−ρ²) Z₁. The fixed worker computes X = 4Φ(A)−2 and Y = −ln Φ(−B), using SciPy's `ndtr` and `log_ndtr`. The latter evaluates the normal log-survival needed for an exponential quantile without subtracting two nearly equal numbers. All arrays are binary64 on ordered [draw,variable] axes. Source columns are [U,V] and output columns are [X,Y].

After 257 pairs, the worker serializes the complete Philox state, including its position within the four-word buffer. It computes the suffix, restores the serialized checkpoint into a second generator and checks exact same-runtime bytes for both raw and transformed suffixes and equality of final generator states. The receipt retains the original sources and outputs in eight chunks of 64 pairs plus separately bound initial, checkpoint, final and suffix identities. The previous R37 512-pair stream remains a separate trial with its original key and consumers.

## Independent checks and joint budget

The standard-library verifier regenerates all source words using ten integer Philox rounds. For each pair it computes the two ideal marginal transforms using scalar trigonometry, `erfc` and `log`. Each raw uniform must agree exactly. Each numeric marginal must agree within the registered absolute or relative binary64 tolerance of 2 × 10⁻¹². This checks the coupling of each original X and Y, including row order. Replaying the mathematics of stored bytes leaves execution authenticity unknown.

At the two marginal medians, X ≤ 0 is A ≤ 0, and Y ≤ ln 2 is B ≤ 0. In the isotropic (Z₀,Z₁) plane the normals defining the two half-planes are separated by angle arccos ρ. Their overlap is a wedge of angle π−arccos ρ, so the quadrant probability is ¼ + arcsin(ρ)/(2π). For two independent observations, the differences of their latent normal pairs, scaled by 1/√2, have the same joint normal law. Strictly increasing marginal transformations preserve the signs of the two differences. The probability of concordance is twice the median-quadrant probability, or ½ + arcsin(ρ)/π. This also gives theoretical Kendall τ = 2 arcsin(ρ)/π.

Each stream has four prespecified probability checks. Two Dvoretzky–Kiefer–Wolfowitz checks use the largest marginal CDF deviation over all 512 order statistics, including both sides of each empirical step. One Hoeffding check uses the observed proportion of 512 median-quadrant hits. A second Hoeffding check uses the fraction of concordant pairs among the 256 disjoint consecutive pairs of observations. Selecting disjoint pairs makes the concordance indicators independent under ideal independent draws. A tie in either variable of a tested pair fails the registered fixture.

The family budget is 0.01 for 12 comparisons. With per-comparison budget 0.01/12, the probability-distance threshold is √[ln(2 × 12 / 0.01)/(2m)], giving 0.087183 for m = 512 and 0.123295 for m = 256. A union bound controls the nominal family error under the model assumptions without requiring independence across the four comparisons. These are finite-sample diagnostics on an exactly replayable pseudorandom realization. The deterministic word-by-word and transform checks also apply.

## Observed original gate

All three first supervised attempts passed at [producer b7370ca](https://github.com/drop0ne/atticus-scientific-computing/commit/b7370ca91f0a3287dda8a974c890e26320530cda) on Debian userland with a shared Linux kernel. The 1,536 source pairs and 1,536 output pairs replayed independently. The largest compact scientific result was 43,925 bytes; the largest worker stdout stream, including protocol frames, was 44,867 bytes under the unchanged 65,536-byte ceiling. Every retained byte is indexed in the [original gate manifest](../evidence/gaussian_copula_001_gate/manifest.json).

| Latent ρ | Observed median quadrant | Reference | Observed concordance | Reference | CDF gaps X / Y |
| ---: | ---: | ---: | ---: | ---: | ---: |
| −0.75 | 0.113281 | 0.115027 | 0.218750 | 0.230053 | 0.060219 / 0.071830 |
| 0 | 0.210938 | 0.250000 | 0.488281 | 0.500000 | 0.054502 / 0.036594 |
| +0.75 | 0.400391 | 0.384973 | 0.738281 | 0.769947 | 0.050482 / 0.041803 |

The falsification tests reverse Y within a chunk while preserving every observed marginal value, generate Y with the opposite correlation using the genuine source stream and original label, and swap complete draw pairs while preserving the entire empirical joint distribution. They rebind chunk and suffix hashes before verification. Tests also cover source paths, checkpoint/final state, observed counts, axes and incomplete studies. [Portable tests](../tests/test_gaussian_copula.py) · [Original test log](../evidence/gaussian_copula_001_gate/falsification.log)

## Functions and replay

| Function | Inputs and outputs | Domain and verification |
| --- | --- | --- |
| `trials.gaussian_copula.run` | One of the three fixed operation IDs. Returns 512 dimensionless raw pairs, 512 transformed pairs and bound diagnostics. | Requires pinned NumPy/SciPy; finite standard binary64, strictly interior correlations, fixed marginals. Advances the Philox state twice to check restart. Work and storage are O(n) except O(n log n) marginal sorting. |
| `tools.verify_gaussian_copula.verify` | Unwrapped result plus optional expected operation ID. Returns observed and theoretical probabilities, CDF distances, thresholds and true compact result size. | Standard-library integer word regeneration and scalar transforms, then recomputed rank and joint checks. Invalid schemas, wrong orientations, mismatched samples and unsupported claims raise a validation error. |
| `tools.verify_gaussian_copula.verify_study` | Map of all three operation IDs to unwrapped results. Returns per-case checks for the complete twelve-comparison family. | Requires all three cases under their original identities. No empirical parameter fitting, arbitrary covariance input, multivariate extension or production admission is implemented. |

For a new supervised case run `tools/run_native_science.py --python /absolute/path/to/pinned/venv/bin/python --operation copula_negative --output new.json` using the pinned supervisor. The cycle driver operates all three. For the first-gate replay, take a clean checkout of the producer above and the separate original evidence directory. The following command verifies outer source/worker bindings, then verifies the actual arrays and the complete family. No numerical-worker launch or NumPy/SciPy installation is required for offline replay on Linux.

```sh
archive=/absolute/path/to/evidence/gaussian_copula_001_gate
python -I -B - "$archive" <<'PYTHON'
import hashlib, json, pathlib, subprocess, sys

archive = pathlib.Path(sys.argv[1])
manifest = json.loads((archive / "manifest.json").read_bytes())
for name, expected in manifest["files"].items():
    raw = (archive / name).read_bytes()
    if (len(raw), hashlib.sha256(raw).hexdigest()) != (expected["bytes"], expected["sha256"]):
        raise ValueError(name)
sys.path.insert(0, str(pathlib.Path.cwd()))
from tools.verify_gaussian_copula import verify_study

results = {}
for op in manifest["operations"]:
    receipt = archive / (op + ".json")
    subprocess.run([sys.executable, "-I", "-B", "tools/run_native_science.py", "--verify",
                    receipt, "--revision", manifest["producer_revision"]], check=True)
    results[op] = json.loads(receipt.read_bytes())["result"]
print(json.dumps(verify_study(results), indent=2))
PYTHON
```
