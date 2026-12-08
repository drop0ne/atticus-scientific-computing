"""Fixed, dimensionless covariance, Philox sampling, Markov and OU trial."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from asc.numerical_arrays import binding
from asc.statistical_arrays import statistical_array

FIXTURE = Path(__file__).with_name("statistical_foundations_v1.json")
DIGEST = "dc46ad60d686ff65140ca27ee14d8a3d57329c370928464bd8c23e519e529b8f"


def covariance(observations, weights, mode):
    """Estimate binary64 covariance and Pearson correlation after explicit complete-case selection."""
    if mode not in {"population", "sample", "frequency_population", "frequency_sample", "reliability_sample"}:
        raise ValueError("weight mode")
    if not observations or not 1 <= len(observations) <= 64 or len(weights) != len(observations):
        raise ValueError("observations")
    width = len(observations[0])
    if not 1 <= width <= 8 or any(len(row) != width or any(v is not None and (
            type(v) not in (float, int) or not math.isfinite(v)) for v in row) for row in observations):
        raise ValueError("observation values")
    if any(type(w) not in (float, int) or not math.isfinite(w) or w < 0 or
           (mode.startswith("frequency") and not float(w).is_integer()) for w in weights):
        raise ValueError("invalid weights")
    weighted = mode not in {"population", "sample"}
    ids = [i for i, row in enumerate(observations) if None not in row and (not weighted or weights[i] > 0)]
    if not ids:
        raise ValueError("no complete positive-weight rows")
    x = np.array([observations[i] for i in ids], dtype=np.float64)
    w = np.array([weights[i] if weighted else 1 for i in ids], dtype=np.float64)
    total = float(w.sum())
    denominator = total
    if mode in {"sample", "frequency_sample"}:
        denominator -= 1
    elif mode == "reliability_sample":
        denominator -= float(w @ w) / total
    if not math.isfinite(denominator) or denominator <= 0:
        raise ValueError("insufficient weight")
    mean = np.average(x, axis=0, weights=w)
    centered = x - mean
    cov = (centered.T * w) @ centered / denominator
    std = np.sqrt(np.diag(cov))
    correlations = [[float(cov[i,j] / (std[i]*std[j])) if std[i] and std[j] else None
                     for j in range(width)] for i in range(width)]
    return {"mode": mode, "used_row_ids": ids, "denominator": denominator,
            "mean": statistical_array([width], ["variable"], mean.tolist()),
            "covariance": statistical_array([width, width], ["variable", "covariable"], cov.ravel().tolist()),
            "correlation": correlations}


def law(variable, value, inverse=False):
    """CDF or generalized inverse for X=U or Y=(U+V)/2 under ideal independent uniforms."""
    if variable not in {"X", "Y"} or not math.isfinite(value):
        raise ValueError("invalid marginal")
    if inverse:
        if not 0 <= value <= 1:
            raise ValueError("invalid quantile probability")
        if variable == "X":
            return value
        return math.sqrt(value/2) if value <= 0.5 else 1-math.sqrt((1-value)/2)
    x = min(1.0, max(0.0, value))
    if variable == "X":
        return x
    return 2*x*x if x <= 0.5 else 1-2*(1-x)**2


def _state(bitgen):
    state = bitgen.state
    return {"bit_generator": state["bit_generator"], "state": {k: v.tolist() for k, v in state["state"].items()},
            "buffer": state["buffer"].tolist(), "buffer_pos": state["buffer_pos"],
            "has_uint32": state["has_uint32"], "uinteger": state["uinteger"]}


def _draw(generator, pairs):
    values = generator.random((pairs, 2))
    values[:, 1] = (values[:, 0] + values[:, 1])/2
    return values


def _sampling(spec):
    """Draw a single stream, serialize its complete checkpoint and reproduce the remainder."""
    key = spec["root_seed"] | (spec["spawn_path"][0] << 64)
    g = np.random.Generator(np.random.Philox(key=key, counter=spec["initial_counter"]))
    initial = _state(g.bit_generator)
    split = spec["checkpoint_after_pairs"]
    count = spec["sample_count"]
    prefix = _draw(g, split)
    checkpoint = _state(g.bit_generator)
    suffix = _draw(g, count-split)
    final = _state(g.bit_generator)
    resumed = np.random.Generator(np.random.Philox(key=0))
    resumed.bit_generator.state = json.loads(json.dumps(checkpoint))
    again = _draw(resumed, count-split)
    if not np.array_equal(again, suffix) or _state(resumed.bit_generator) != final:
        raise ValueError("Philox restart")
    values = np.concatenate((prefix, suffix))
    chunks = []
    width = spec["chunk_pairs"]
    for start in range(0, count, width):
        chunk = values[start:start+width]
        a = statistical_array([len(chunk), 2], ["draw", "variable"], chunk.ravel().tolist())
        chunks.append({"first_draw": start, "samples": a, "sha256": binding(a)})
    centered = values - 0.5
    moments = [*values.mean(axis=0).tolist(), *(centered**2).mean(axis=0).tolist(),
               float(np.mean(centered[:, 0]*centered[:, 1]))]
    cdfs, quantiles, empirical_cdfs, empirical_quantiles = {}, {}, {}, {}
    for i, name in enumerate(("X", "Y")):
        cdfs[name] = [float(law(name, x)) for x in spec["cdf_grid"]]
        quantiles[name] = [float(law(name, p, True)) for p in spec["quantile_probabilities"]]
        empirical_cdfs[name] = [float(np.mean(values[:,i] <= x)) for x in spec["cdf_grid"]]
        empirical_quantiles[name] = np.quantile(values[:, i], spec["quantile_probabilities"],
                                                 method="inverted_cdf").tolist()
    identity = {k: spec[k] for k in ("generator", "bit_generator", "root_seed", "spawn_path", "ordering",
                                      "key_words_little_endian", "sample_count", "checkpoint_after_pairs")}
    return {"variables": ["X", "Y"], "stream": identity, "initial": initial, "checkpoint": checkpoint, "final": final,
            "restart_suffix_sha256": binding(again.tolist()), "chunks": chunks, "moments": moments,
            "cdf": cdfs, "quantiles": quantiles, "empirical_cdf": empirical_cdfs,
            "empirical_quantiles": empirical_quantiles}


def markov_power(transition, steps):
    """Compute P^steps for a finite dimensionless row-stochastic transition matrix."""
    p = np.asarray(transition, dtype=np.float64)
    if (p.ndim != 2 or not 1 <= p.shape[0] <= 8 or p.shape[0] != p.shape[1] or
            not np.isfinite(p).all() or (p < 0).any() or
            not np.allclose(p.sum(axis=1), 1, rtol=0, atol=2e-13)):
        raise ValueError("invalid stochastic matrix")
    if type(steps) is not int or not 0 <= steps <= 64:
        raise ValueError("Markov steps")
    a = np.linalg.matrix_power(p, steps)
    return statistical_array(list(a.shape), ["from_state", "to_state"], a.ravel().tolist())


def ou_transition(x0, mu, kappa, sigma, dt):
    """Conditional mean and variance of a scalar OU process with constant coefficients."""
    if not all(map(math.isfinite, (x0, mu, kappa, sigma, dt))) or kappa <= 0 or sigma < 0 or dt < 0:
        raise ValueError("OU parameters")
    m = mu + (x0-mu)*math.exp(-kappa*dt)
    v = sigma*sigma*(-math.expm1(-2*kappa*dt))/(2*kappa)
    return {"dt": dt, "sigma": sigma, "mean": float(m), "variance": float(v)}


def _negative():
    trials = {
        "bad_weight": lambda: covariance([[1]], [-1], "frequency_population"),
        "empty_complete_rows": lambda: covariance([[None]], [1], "population"),
        "insufficient_weight": lambda: covariance([[1]], [2], "reliability_sample"),
        "negative_transition": lambda: markov_power([[1.1,-0.1],[0,1]], 1),
        "unnormalized_transition": lambda: markov_power([[0.2,0.5],[0,1]], 1),
        "negative_dt": lambda: ou_transition(1,0,1,1,-1),
        "nonpositive_kappa": lambda: ou_transition(1,0,0,1,1),
        "negative_sigma": lambda: ou_transition(1,0,1,-1,1),
        "invalid_quantile": lambda: law("Y", 1.5, True)}
    rejected = {}
    for name, trial in trials.items():
        try:
            trial()
        except ValueError as exc:
            rejected[name] = str(exc)
        else:
            raise ValueError(f"control accepted: {name}")
    return rejected


def run():
    """Execute the preregistered NumPy trial and validate its bounded result before return."""
    from tools.verify_statistical_foundations import verify
    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("statistical fixture binding")
    spec = json.loads(raw)
    cov, mark, ou = (spec[k] for k in ("covariance", "markov", "ou"))
    checks = {}
    for name, matrix in cov["psd_controls"].items():
        eig = np.linalg.eigvalsh(matrix)
        tol = cov["eig_relative_tolerance"]*max(1, float(np.max(np.abs(eig))))
        checks[name] = {"eigenvalues": eig.tolist(), "psd": bool(eig[0] >= -tol), "repair": "NONE",
                        "original_sha256": binding(matrix)}
    result = {"status":"PASS", "schema":"ASC-STAT-FOUNDATIONS-RESULT-1", "fixture_sha256": DIGEST,
              "numpy": np.__version__, "scope": spec["scope"], "empirical_validation": spec["empirical_validation"],
              "variable_ids": cov["variable_ids"], "state_ids": mark["state_ids"],
              "covariance": [covariance(cov["observations"], cov["weights"], m) for m in cov["cases"]],
              "matrix_checks": checks, "sampling": _sampling(spec["sampling"]),
              "markov": [markov_power(mark["transition"], t) for t in mark["steps"]],
              "ou": [ou_transition(ou["x0"], ou["mu"], ou["kappa"], ou["sigma"], t) for t in ou["dt"]] +
                    [ou_transition(ou["x0"], ou["mu"], ou["kappa"], 0, ou["deterministic_dt"])],
              "negative_controls": _negative()}
    verify(result)
    return result
