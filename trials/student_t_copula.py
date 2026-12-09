"""Fixed bivariate t2 copula. Each shard retains every uniform, sample and restart state."""
import json
from pathlib import Path

import numpy as np
from scipy.special import stdtr

from asc.numerical_arrays import binding
from asc.registered_results import checked_json
from asc.statistical_arrays import statistical_array
from trials.statistical_foundations import _state

FIXTURE = Path(__file__).with_name("student_t_copula_v1.json")
DIGEST = "b2297599a47000d341a6c81cfadcbd1dd40ee9c99012d718941bac512ce7ea85"


def _transform(raw, rho):
    """Map [U,V,W] to two marginals using a shared exponential scale and SciPy's t CDF."""
    radius = np.sqrt(-2 * np.log1p(-raw[:, 0]))
    angle = (2 * np.pi) * raw[:, 1]
    z0 = radius * np.cos(angle)
    z1 = radius * np.sin(angle)
    scale = np.sqrt(-np.log1p(-raw[:, 2]))
    if np.any(scale <= 0) or not np.isfinite(scale).all():
        raise ValueError("Invalid shared scale; shard rejected")
    a = z0 / scale
    b = (rho * z0 + np.sqrt(1 - rho * rho) * z1) / scale
    small_a = stdtr(2, -np.abs(a))
    small_b = stdtr(2, -np.abs(b))
    x = 4 * np.where(a < 0, small_a, 1 - small_a) - 2
    y = np.where(b >= 0, -np.log(small_b), -np.log1p(-small_b))
    values = np.column_stack((x, y))
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite transformed sample")
    return values


def _counts(samples, guard):
    """Count finite-threshold events and consecutive disjoint-pair concordances."""
    px = (samples[:, 0] + 2) / 4
    py = -np.expm1(-samples[:, 1])
    for cdf in (px, py):
        for threshold in (0.1, 0.5, 0.9):
            if np.any(np.abs(cdf - threshold) <= guard):
                raise ValueError("Ambiguous CDF threshold")
    xlo, xhi = px <= 0.1, px >= 0.9
    ylo, yhi = py <= 0.1, py >= 0.9
    diffs = samples[::2] - samples[1::2]
    if np.any(diffs == 0):
        raise ValueError("Unresolved disjoint-pair tie")
    tails = {"LL": xlo & ylo, "UU": xhi & yhi, "UL": xhi & ylo, "LU": xlo & yhi}
    return {"quadrant_count": int(np.count_nonzero((px <= 0.5) & (py <= 0.5))),
            "concordant_count": int(np.count_nonzero((diffs[:, 0] < 0) == (diffs[:, 1] < 0))),
            "tail_counts": {key: int(np.count_nonzero(mask)) for key, mask in tails.items()}}


def run(operation):
    """Generate exactly one named shard, restore a fresh Philox instance, then verify it."""
    from tools.verify_student_t_copula import verify

    spec = checked_json(FIXTURE, 5718, DIGEST)
    if type(operation) is not str or operation not in spec["operations"]:
        raise ValueError("Unregistered Student-t operation")
    case, stream = spec["operations"][operation], spec["stream"]
    key = stream["root_seed"] + (case["key_high"] << 64)
    rng = np.random.Generator(np.random.Philox(key=key, counter=stream["initial_counter"]))
    split = stream["restart_after_rows"]
    remaining = stream["rows_per_shard"] - split
    initial = _state(rng.bit_generator)
    prefix = rng.random((split, 3))
    prefix_xy = _transform(prefix, case["rho"])
    checkpoint = _state(rng.bit_generator)
    serialized_checkpoint = json.dumps(checkpoint)
    suffix = rng.random((remaining, 3))
    suffix_xy = _transform(suffix, case["rho"])
    final = _state(rng.bit_generator)
    original_digest = binding([suffix.tolist(), suffix_xy.tolist()])

    restored = np.random.Generator(np.random.Philox(key=0))
    restored.bit_generator.state = json.loads(serialized_checkpoint)
    replay = restored.random((remaining, 3))
    replay_xy = _transform(replay, case["rho"])
    restored_final = _state(restored.bit_generator)
    restored_digest = binding([replay.tolist(), replay_xy.tolist()])
    restart_verified = (suffix.tobytes() == replay.tobytes() and suffix_xy.tobytes() == replay_xy.tobytes()
                        and final == restored_final and original_digest == restored_digest)
    if not restart_verified:
        raise ValueError("Actual Student-t restart differs")

    raw = np.vstack((prefix, suffix))
    values = np.vstack((prefix_xy, suffix_xy))
    chunks = []
    width = stream["chunk_rows"]
    for start in range(0, len(raw), width):
        chunk = {"first_draw": case["row_offset"] + start}
        for name, matrix in (("source_uniforms", raw), ("marginals", values)):
            chunk[name] = statistical_array([width, matrix.shape[1]], ["draw", "variable"],
                                            matrix[start:start + width].ravel().tolist())
        chunks.append({**chunk, "sha256": binding(chunk)})
    report = {"schema": "ASC-STUDENT-T-COPULA-RESULT-1", "status": "PASS", "operation": operation,
              "fixture_sha256": DIGEST, "scope": spec["scope"], "production_enabled": False,
              "empirical_validation": spec["empirical_validation"], "df": spec["df"], **case,
              "stream": stream, "source_ids": ["U", "V", "W"], "variable_ids": ["X", "Y"],
              "initial": initial, "checkpoint": checkpoint, "final": final, "restored_final": restored_final,
              "restart_verified": restart_verified, "restart_suffix_sha256": original_digest,
              "restored_suffix_sha256": restored_digest, "chunks": chunks,
              "observed": _counts(values, spec["threshold_guard_probability"])}
    verify(report, operation)
    return report
