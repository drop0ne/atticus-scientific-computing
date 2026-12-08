"""Fixed rectangular-plate partitions, computed by sparse implicit time stepping."""
import hashlib
import json
import math
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.spatial_mesh import RectangularMesh
from trials.sparse_stencil import dirichlet_operator

FIXTURE = Path(__file__).with_name("heat_plate_v1.json")
FIXTURE_SHA256 = "7bad2101d64aa491214e97a77b56da881ffe541669148f15eab7ca8e881f303b"


def rectangular_operator(mesh):
    """Positive five-point Dirichlet operator (1/m²), interior row-major (y,x) ordering."""
    from scipy.sparse import eye_array, kron

    mx, my = mesh.nx - 1, mesh.ny - 1
    inv_dx, inv_dy = mesh.nx / mesh.length_x, mesh.ny / mesh.length_y
    sx, sy = inv_dx * inv_dx, inv_dy * inv_dy
    if min(sx, sy) <= 0.0 or not math.isfinite(2 * (sx + sy)):
        raise ValueError("unrepresentable rectangular stencil weights")
    operator = kron(eye_array(my), dirichlet_operator(mx), format="csr") * sx
    operator += kron(dirichlet_operator(my), eye_array(mx), format="csr") * sy
    operator.sort_indices()
    return operator


def outward_powers(interior, mesh, conductivity, thickness):
    """Four outward powers (W) of a (y,x) interior excess-K array with fixed zero edge excess."""
    if interior.shape != (mesh.ny - 1, mesh.nx - 1):
        raise ValueError("interior (y,x) shape")
    cx = conductivity * thickness * mesh.dy / mesh.dx
    cy = conductivity * thickness * mesh.dx / mesh.dy
    return {"left": float(cx * interior[:, 0].sum()), "right": float(cx * interior[:, -1].sum()),
            "bottom": float(cy * interior[0, :].sum()), "top": float(cy * interior[-1, :].sum())}


def _operator_binding(matrix):
    entries = []
    for row in range(matrix.shape[0]):
        for at in range(matrix.indptr[row], matrix.indptr[row+1]):
            entries.append([row, int(matrix.indices[at]), float(matrix.data[at])])
    return {"shape": list(matrix.shape), "nnz": len(entries), "entries_sha256": binding(entries)}


def run(operation):
    """Advance and independently verify one named partition of the preregistered SI plate."""
    import numpy as np
    from scipy.sparse import eye_array
    from scipy.sparse.linalg import splu
    from tools.verify_heat_plate import verify

    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIXTURE_SHA256:
        raise ValueError("plate fixture changed")
    spec = json.loads(raw)
    if type(operation) is not str or operation not in spec["operations"]:
        raise ValueError("unregistered plate partition")
    config = spec["operations"][operation]
    geometry = spec["geometry"]
    mesh = RectangularMesh(geometry["length_x_m"], geometry["length_y_m"], *config["intervals_xy"])
    thickness = geometry["thickness_m"]
    material = spec["material"]
    capacity = material["density_kg_m3"] * material["specific_heat_J_kg_K"]
    k = material["conductivity_W_m_K"]
    times = spec["observation_times_s"]
    steps = config["steps"]
    dt = times[-1] / steps
    matrix = rectangular_operator(mesh)
    term = (dt * k / (2 * capacity)) * matrix
    identity = eye_array(matrix.shape[0], format="csr")
    solve = splu((identity + term).tocsc(), permc_spec="NATURAL").solve
    rhs_matrix = identity - term
    ix = np.arange(1, mesh.nx)
    iy = np.arange(1, mesh.ny)[:, None]
    u = spec["initial_excess_amplitude_K"] * np.sin(iy*np.pi/mesh.ny) * np.sin(ix*np.pi/mesh.nx)
    probe = 1.0 + ix + iy*(iy + 1)
    probe_W = outward_powers(probe, mesh, k, thickness)
    powers = outward_powers(u, mesh, k, thickness)
    face_powers = {face: [] for face in powers}
    heat = {face: 0.0 for face in powers}
    face_heats = {face: [] for face in powers}
    temperatures, energies = [], []
    for step in range(steps + 1):
        if step % (steps // (len(times) - 1)) == 0:
            absolute = np.full((mesh.ny + 1, mesh.nx + 1), spec["boundary_temperature_K"])
            absolute[1:-1, 1:-1] += u
            temperatures.extend(absolute.ravel().tolist())
            energies.append(float(capacity * thickness * mesh.dx * mesh.dy * u.sum()))
            for face in heat:
                face_heats[face].append(heat[face])
                face_powers[face].append(powers[face])
        if step == steps:
            break
        u = solve(rhs_matrix @ u.ravel()).reshape(u.shape)
        next_powers = outward_powers(u, mesh, k, thickness)
        for face in heat:
            heat[face] += dt * 0.5 * (powers[face] + next_powers[face])
        powers = next_powers
    field = mesh.nodal_history(len(times), temperatures, "K")
    def series(values, unit):
        return quantity_array([len(times)], ["time"], values, unit)
    result = {
        "schema": "ASC-S2-PLATE-1-RESULT", "status": "PASS", "empirical_validation": "NOT_RUN",
        "operation": operation, "fixture": spec, "fixture_sha256": FIXTURE_SHA256,
        "mesh": mesh.as_record(), "operator": _operator_binding(matrix), "face_probe_W": probe_W,
        "times": series(times, "s"), "completed_steps": steps, "dt_s": dt,
        "temperature": field, "temperature_sha256": binding(field),
        "stored_excess_energy": series(energies, "J"),
        "boundary_power_out": {face: series(v, "W") for face, v in face_powers.items()},
        "cumulative_heat_out": {face: series(v, "J") for face, v in face_heats.items()},
    }
    verify(result, operation)
    return result
