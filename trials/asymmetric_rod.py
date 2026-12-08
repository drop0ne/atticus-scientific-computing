"""Fixed multimode conduction in a rod with distinct isothermal ends."""

import hashlib
import json
from pathlib import Path

from asc.numerical_arrays import quantity_array
from trials.heat_rod import StepBudgetExceeded
from trials.sparse_stencil import dirichlet_operator

FIXTURE = Path(__file__).with_name("asymmetric_rod_v1.json")
FIXTURE_SHA256 = "63e8ea6345fba30e1316857f6c75044de0d54f1cc05a084428f43897bacd4829"


def _fixture():
    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError("asymmetric fixture digest")
    return json.loads(raw)


def dirichlet_lift(coordinates_m, length_m, left_K, right_K):
    """Return the unique affine lift through the two rod ends, in kelvin."""
    import numpy as np

    x = np.asarray(coordinates_m, dtype=np.float64)
    if (x.ndim != 1 or x.size < 2 or not np.isfinite(x).all()
            or not np.isfinite([length_m, left_K, right_K]).all() or length_m <= 0
            or x[0] != 0 or x[-1] != length_m or np.any(np.diff(x) <= 0)):
        raise ValueError("rod lifting domain")
    lift = left_K + (right_K - left_K) * (x / length_m)
    lift[-1] = right_K
    if not np.isfinite(lift).all():
        raise ValueError("rod lifting overflow")
    return lift


def _solve(rod, n, steps, budget, on_first_step=None):
    """Solve the homogeneous excess on the lifted grid and meter each physical face."""
    import numpy as np
    from scipy.sparse import eye_array
    from scipy.sparse.linalg import splu

    length, area = rod["geometry"]["length_m"], rod["geometry"]["cross_section_m2"]
    material = rod["material"]
    capacity = material["density_kg_m3"] * material["specific_heat_J_kg_K"]
    conductivity = material["conductivity_W_m_K"]
    times = rod["observation_times_s"]
    h, dt = length / (n + 1), times[-1] / steps
    alpha = conductivity / capacity
    x = np.linspace(0, length, n + 2)
    left_K, right_K = rod["boundaries_K"]["left"], rod["boundaries_K"]["right"]
    lift = dirichlet_lift(x, length, left_K, right_K)
    u = sum(mode["amplitude_K"] * np.sin(mode["mode"] * np.pi * x[1:-1] / length)
            for mode in rod["initial_modes"])
    half = (0.5 * alpha * dt / h**2) * dirichlet_operator(n)
    identity = eye_array(n, format="csr")
    implicit = splu((identity + half).tocsc(), permc_spec="NATURAL")
    explicit = identity - half
    scale = conductivity * area / h

    def powers(interior):
        return np.array([(interior[0] - left_K) * scale, (interior[-1] - right_K) * scale])

    interior = lift[1:-1] + u
    power = powers(interior)
    cumulative = np.zeros(2)
    fields, watts, joules, energies = [], [], [], []

    def observe():
        fields.extend([left_K, *interior.tolist(), right_K])
        watts.append(power.tolist())
        joules.append(cumulative.tolist())
        # Trapezoidal end half-volumes have fixed temperatures.
        energies.append(float(capacity * area * h * (sum(interior - left_K) + 0.5 * (right_K - left_K))))

    observe()
    for step in range(1, steps + 1):
        if step > budget:
            raise StepBudgetExceeded(step - 1)
        u = implicit.solve(explicit @ u)
        interior = lift[1:-1] + u
        if step == 1 and on_first_step is not None:
            on_first_step(step, float(interior[0]))
        next_power = powers(interior)
        cumulative += 0.5 * dt * (power + next_power)
        power = next_power
        if step % (steps // (len(times) - 1)) == 0:
            observe()

    def series(values, unit):
        return quantity_array([len(times)], ["time"], values, unit)

    case = {"interior_nodes": n, "completed_steps": steps, "dt_s": dt,
            "coordinates": quantity_array([n + 2], ["space"], x.tolist(), "m"),
            "times": series(times, "s"),
            "temperature": quantity_array([len(times), n + 2], ["time", "space"], fields, "K"),
            "stored_energy": series(energies, "J")}
    for index, face in enumerate(("left", "right")):
        case[face + "_out_W"] = series([p[index] for p in watts], "W")
        case[face + "_out_J"] = series([q[index] for q in joules], "J")
    return case


def cancel_probe(on_step):
    """Enter the fixed sparse solve and signal the supervisor after the first computed step."""
    rod = _fixture()
    space = rod["space_study"]
    return _solve(rod, space["interior_nodes"][0], space["time_steps"], space["time_steps"], on_step)


def run():
    """Return all six fixed histories and the outcome of a step-budget interruption."""
    from tools.verify_asymmetric_rod import verify

    rod = _fixture()
    controls = rod["controls"]
    try:
        _solve(rod, controls["interior_nodes"], controls["requested_steps"], controls["stop_after_steps"])
    except StepBudgetExceeded as exc:
        interrupted = {"status": "STEP_BUDGET_EXCEEDED", "completed_steps": exc.args[0], "accepted_field": None}
    else:
        raise ValueError("asymmetric step budget")

    space, time = rod["space_study"], rod["time_study"]
    schedule = [(n, space["time_steps"]) for n in space["interior_nodes"]]
    schedule.extend((time["interior_nodes"], steps) for steps in time["time_steps"])
    result = {"schema": "ASC-S2-ASYMMETRIC-ROD-RESULT-1", "status": "PASS", "fixture": rod,
              "fixture_sha256": FIXTURE_SHA256, "interrupted": interrupted, "empirical_validation": "NOT_RUN",
              "cases": [_solve(rod, n, steps, steps) for n, steps in schedule]}
    verify(result)
    return result
