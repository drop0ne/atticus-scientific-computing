"""Fixed dimensionless bivariate Gaussian copula with complete Philox and marginal draws."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.special import log_ndtr, ndtr

from asc.numerical_arrays import binding
from asc.statistical_arrays import statistical_array
from trials.statistical_foundations import _state

FIXTURE = Path(__file__).with_name("gaussian_copula_v1.json")
DIGEST = "2d7fd3e687f81dbe25d0abd77e0ec9a14d8164f85c7eb9587feb914534ebd968"


def _draw(generator, count, rho):
    """Draw a two-uniform source per row, then return sources and dimensionless marginal values."""
    source = generator.random((count, 2))
    radius = np.sqrt(-2*np.log1p(-source[:, 0]))
    phase = 2*np.pi*source[:, 1]
    first, noise = radius*np.cos(phase), radius*np.sin(phase)
    second = rho*first + math.sqrt(1-rho*rho)*noise
    values = np.column_stack((4*ndtr(first)-2, -log_ndtr(-second)))
    return source, values


def _diagnostics(values):
    """Compute marginal empirical-CDF sup distances, median-quadrant count and disjoint concordance."""
    n = len(values)
    lo, hi = np.arange(n)/n, np.arange(1, n+1)/n
    cdfs = [(np.sort(values[:, 0])+2)/4, -np.expm1(-np.sort(values[:, 1]))]
    distances = [float(max(np.max(cdf-lo), np.max(hi-cdf))) for cdf in cdfs]
    quadrant = np.count_nonzero((values[:,0] <= 0) & (values[:,1] <= math.log(2)))
    differences = values[::2]-values[1::2]
    if np.any(differences == 0):
        raise ValueError("unresolved disjoint-pair tie")
    concordant = np.count_nonzero(np.signbit(differences[:,0]) == np.signbit(differences[:,1]))
    return {"marginal_dkw": distances, "quadrant_count": int(quadrant), "concordant_count": int(concordant)}


def run(operation):
    """Run one registered stream with a serialized mid-buffer Philox restart and bounded result."""
    from tools.verify_gaussian_copula import verify

    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("copula registration")
    spec = json.loads(raw)
    if operation not in spec["operations"]:
        raise ValueError("unregistered copula operation")
    case, stream = spec["operations"][operation], spec["stream"]
    rho, count = case["rho"], stream["sample_pairs"]
    split, width = stream["restart_after_pairs"], stream["chunk_pairs"]
    key = stream["root_seed"] | (case["spawn_path"][0] << 64)
    generator = np.random.Generator(np.random.Philox(key=key, counter=stream["initial_counter"]))
    initial = _state(generator.bit_generator)
    raw_prefix, prefix = _draw(generator, split, rho)
    checkpoint = _state(generator.bit_generator)
    raw_suffix, suffix = _draw(generator, count-split, rho)
    final = _state(generator.bit_generator)
    restored = np.random.Generator(np.random.Philox(key=0))
    restored.bit_generator.state = json.loads(json.dumps(checkpoint))
    repeated_raw, repeated = _draw(restored, count-split, rho)
    if (repeated_raw.tobytes() != raw_suffix.tobytes() or repeated.tobytes() != suffix.tobytes()
            or final != _state(restored.bit_generator)):
        raise ValueError("copula restart")
    sources = np.vstack((raw_prefix,raw_suffix))
    values = np.vstack((prefix,suffix))
    chunks = []
    for first in range(0, count, width):
        chunk = {"first_draw": first}
        for name, matrix in (("source_uniforms",sources),("marginals",values)):
            chunk[name] = statistical_array([width,2], ["draw","variable"],
                                            matrix[first:first+width].ravel().tolist())
        chunks.append({**chunk, "sha256": binding(chunk)})
    result = {"schema": "ASC-GAUSSIAN-COPULA-RESULT-1", "status": "PASS", "operation": operation,
              "fixture_sha256": DIGEST, "scope": spec["scope"], "empirical_validation": spec["empirical_validation"],
              "production_enabled": False, "rho": rho, "spawn_path": case["spawn_path"], "stream": stream,
              "source_ids": ["U","V"], "variable_ids": ["X","Y"], "initial": initial,
              "checkpoint": checkpoint, "final": final, "chunks": chunks,
              "restart_suffix_sha256": binding([repeated_raw.tolist(), repeated.tolist()]),
              "observed": _diagnostics(values)}
    verify(result, operation)
    return result
