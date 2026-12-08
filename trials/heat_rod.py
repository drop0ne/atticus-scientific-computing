"""Fixed synthetic rod histories computed with sparse Crank–Nicolson time steps."""

import hashlib
import json
from pathlib import Path

from asc.numerical_arrays import quantity_array
from trials.sparse_stencil import dirichlet_operator


FIXTURE = Path(__file__).with_name("heat_rod_v1.json")
FIXTURE_SHA256 = "9366c6c37a31f9f9e4ac91c5f3ec726fc8983381271fefc546f78b2705870013"


class StepBudgetExceeded(Exception):
    """A fixed run stopped before its next linear solve."""


def _solve(rod, n, steps, budget):
    """Advance the fixed rod, sampling temperature and both independently accumulated end heats."""
    import numpy as np
    from scipy.sparse import eye_array
    from scipy.sparse.linalg import splu

    geometry, material = rod["geometry"], rod["material"]
    area, length = geometry["cross_section_m2"], geometry["length_m"]
    k = material["conductivity_W_m_K"]
    alpha = k / (material["density_kg_m3"] * material["specific_heat_J_kg_K"])
    times = rod["observation_times_s"]
    h, dt = length / (n + 1), times[-1] / steps
    x = np.linspace(0.0, length, n + 2)
    field = rod["initial_mode"]["amplitude_K"] * np.sin(np.pi * x[1:-1] / length)
    term = (0.5 * alpha * dt / h**2) * dirichlet_operator(n)
    identity = eye_array(n, format="csr")
    left = splu((identity + term).tocsc(), permc_spec="NATURAL")
    right = identity - term
    temperatures = [[0.0, *field.tolist(), 0.0]]
    heat_left, heat_right = [0.0], [0.0]
    left_total = right_total = 0.0
    weight = 0.5 * dt * k * area / h
    for step in range(1, steps + 1):
        if step > budget:
            raise StepBudgetExceeded(step - 1)
        updated = left.solve(right @ field)
        # Homogeneous end temperatures. Use the face powers at BOTH ends of each time step.
        left_total += weight * (field[0] + updated[0])
        right_total += weight * (field[-1] + updated[-1])
        field = updated
        if step % (steps // (len(times) - 1)) == 0:
            temperatures.append([0.0, *field.tolist(), 0.0])
            heat_left.append(float(left_total))
            heat_right.append(float(right_total))
    return {
        "interior_nodes": n, "completed_steps": steps, "dt_s": dt,
        "coordinates": quantity_array([n + 2], ["space"], x.tolist(), "m"),
        "times": quantity_array([len(times)], ["time"], list(times), "s"),
        "temperature_difference": quantity_array([len(times), n + 2], ["time", "space"],
                                                  [v for row in temperatures for v in row], "K"),
        "cumulative_left_out": quantity_array([len(times)], ["time"], heat_left, "J"),
        "cumulative_right_out": quantity_array([len(times)], ["time"], heat_right, "J"),
    }


def run():
    """Execute the six preregistered binary64 histories and a real premature-stop control."""
    from tools.verify_heat_rod import verify

    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError("heat fixture differs from the registered problem")
    rod = json.loads(raw)
    fail = rod["failure_control"]
    try:
        _solve(rod, fail["interior_nodes"], fail["requested_steps"], fail["permitted_steps"])
    except StepBudgetExceeded as exc:
        stopped = {"status": "STEP_BUDGET_EXCEEDED", "completed_steps": exc.args[0], "accepted_field": None}
    else:
        raise ValueError("step budget did not interrupt the rod calculation")
    space, time = rod["space_study"], rod["time_study"]
    cases = [_solve(rod, n, space["time_steps"], space["time_steps"]) for n in space["interior_nodes"]]
    cases.extend(_solve(rod, time["interior_nodes"], steps, steps) for steps in time["time_steps"])
    result = {"schema": "ASC-S1-HEAT-RESULT-1", "status": "PASS", "fixture": rod,
              "fixture_sha256": FIXTURE_SHA256, "cases": cases, "interrupted": stopped,
              "empirical_validation": "NOT_RUN"}
    verify(result)
    return result
