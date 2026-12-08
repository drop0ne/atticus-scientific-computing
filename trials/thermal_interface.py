"""Fixed two-material, cell-centred thermal interface trial with conservative face powers."""

import hashlib
import json
import math
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.spatial_mesh import RectangularMesh

FIXTURE = Path(__file__).with_name("thermal_interface_v1.json")
FIXTURE_SHA256 = "4070b98b1de108a5b85b8bded664b4d3da60a846366f8451c0d405d8c932063b"


def face_conductance(area, d_left, k_left, d_right, k_right):
    """Perfect-contact conductance in W/K, from area in m², distances in m and k in W/(m K)."""
    if any(not math.isfinite(v) or v <= 0 for v in (area, d_left, k_left, d_right, k_right)):
        raise ValueError("positive finite face geometry and conductivity required")
    resistance = d_left/k_left + d_right/k_right
    if not math.isfinite(resistance) or resistance <= 0:
        raise ValueError("unrepresentable face resistance")
    conductance = area / resistance
    if not math.isfinite(conductance) or conductance <= 0:
        raise ValueError("unrepresentable face conductance")
    return conductance


def assemble_conduction(mesh, thickness, k_by_x):
    """Assemble positive cell Laplacian in W/K on an insulated rectangle, row-major (y,x)."""
    import numpy as np
    from scipy.sparse import coo_array

    k = np.asarray(k_by_x, dtype=float)
    if (k.shape != (mesh.nx,) or not np.all(np.isfinite(k)) or np.any(k <= 0)
            or not math.isfinite(thickness) or thickness <= 0):
        raise ValueError("positive finite per-column conductivities and thickness required")
    cells = np.arange(mesh.ny * mesh.nx).reshape(mesh.ny, mesh.nx)
    horizontal = [face_conductance(thickness*mesh.dy, mesh.dx/2, a, mesh.dx/2, b)
                  for a, b in zip(k[:-1], k[1:])]
    vertical = [face_conductance(thickness*mesh.dx, mesh.dy/2, a, mesh.dy/2, a) for a in k]
    weights = np.concatenate((np.tile(horizontal, mesh.ny), np.tile(vertical, mesh.ny - 1)))
    first = np.concatenate((cells[:, :-1].ravel(), cells[:-1, :].ravel()))
    second = np.concatenate((cells[:, 1:].ravel(), cells[1:, :].ravel()))
    rows = np.concatenate((first, second, first, second))
    columns = np.concatenate((first, second, second, first))
    values = np.concatenate((weights, weights, -weights, -weights))
    return coo_array((values, (rows, columns)), shape=(cells.size, cells.size)).tocsr()


def solve_steady(mesh, thickness, k_by_x, source_W, left_K, right_K):
    """Solve a fixed end-Dirichlet, insulated-y cell balance for absolute temperatures in K."""
    import numpy as np
    from scipy.sparse import diags_array
    from scipy.sparse.linalg import splu

    source = np.asarray(source_W, dtype=float)
    if (source.shape != (mesh.ny, mesh.nx) or not np.isfinite(source).all()
            or not all(math.isfinite(value) for value in (left_K, right_K))):
        raise ValueError("finite cell source powers and end temperatures required")
    operator = assemble_conduction(mesh, thickness, k_by_x)
    ends = np.zeros_like(source)
    ends[:, 0] = thickness*mesh.dy * k_by_x[0] / (0.5*mesh.dx)
    ends[:, -1] = thickness*mesh.dy * k_by_x[-1] / (0.5*mesh.dx)
    matrix = operator + diags_array(ends.ravel(), format="csr")
    rhs = source.copy()
    rhs[:, -1] += ends[:, -1] * (right_K - left_K)
    return left_K + splu(matrix.tocsc()).solve(rhs.ravel()).reshape(source.shape)


def _registered():
    data = FIXTURE.read_bytes()
    if hashlib.sha256(data).hexdigest() != FIXTURE_SHA256:
        raise ValueError("interface registration")
    return json.loads(data)


def _compute(operation, on_first_step=None):
    import numpy as np
    from scipy.sparse import diags_array
    from scipy.sparse.linalg import splu

    spec = _registered()
    config = spec["operations"][operation]
    geom = spec["geometry"]
    mesh = RectangularMesh(geom["length_x_m"], geom["length_y_m"], *config["cells_xy"])
    thickness, cut = geom["thickness_m"], geom["interface_x_m"]
    mid = mesh.nx // 2
    if mesh.dx*mid != cut:
        raise ValueError("unaligned material interface")
    left = spec["materials"]["left"]
    right = spec["materials"]["left" if config.get("homogeneous", False) else "right"]
    nx, ny = mesh.nx, mesh.ny
    x = (np.arange(nx) + 0.5)*mesh.dx
    y = (np.arange(ny) + 0.5)*mesh.dy
    k_l, k_r = left["conductivity_W_m_K"], right["conductivity_W_m_K"]
    k = np.where(x < cut, k_l, k_r)
    cap = np.where(x < cut, left["volumetric_capacity_J_m3_K"], right["volumetric_capacity_J_m3_K"])
    volume = thickness * mesh.dx * mesh.dy
    mass = cap * volume
    if not np.isfinite(mass).all() or np.any(mass <= 0):
        raise ValueError("positive finite cell heat capacities required")

    area = thickness * mesh.dy
    resistance = cut / k_l + (mesh.length_x - cut) / k_r
    fraction = (np.minimum(x, cut)/k_l + np.maximum(x-cut, 0)/k_r) / resistance
    profile = spec["manufactured"]
    reference, delta = profile["reference_K"], profile["steady_difference_K"]
    ramp, sigma = profile["ramp_time_s"], profile["decay_rate_per_s"]
    spatial_cosine = profile["cosine_amplitude_K"] * np.cos(math.pi * y[:, None]/mesh.length_y)
    rate = (math.pi / mesh.length_y)**2 * k / cap
    coeff = face_conductance(area, mesh.dx/2, k_l, mesh.dx/2, k_r)
    regions = {"left": slice(None, mid), "right": slice(mid, None)}
    times = spec["observation_times_s"]
    steps, dt = config["steps"], times[-1]/config["steps"]
    operator = assemble_conduction(mesh, thickness, k)
    storage = diags_array(np.tile(mass, ny), format="csr")
    factor = splu((storage + dt/2 * operator).tocsc())
    explicit = storage - dt/2 * operator

    def loads(t):
        source = mass * (delta*fraction/ramp + (rate - sigma)*spatial_cosine * math.exp(-sigma*t))
        left_out = delta * (1 + t/ramp) * area / resistance
        effective = source.copy()
        effective[:, 0] -= left_out
        effective[:, -1] += left_out
        return source, effective, left_out

    u = delta*fraction + spatial_cosine
    src, effective, end_power = loads(0.)
    src_sum, sum_u = np.zeros_like(u), np.zeros_like(u)
    contact_power = coeff * (u[:, mid-1] - u[:, mid])
    contact_j = left_j = 0.
    field, means, sources, traces, contacts, heats = [], [], [], [], [], []
    end_w, end_j = [], []
    region_e = {name: [] for name in regions}
    region_q = {name: [] for name in regions}
    totals = dict.fromkeys(regions, 0.)

    def observe():
        field.extend((reference + u).ravel().tolist())
        traces.extend((reference + u[:, mid-1] - contact_power*mesh.dx/(2*k_l*area)).tolist())
        contacts.extend(contact_power.tolist())
        heats.append(float(contact_j))
        end_w.append(float(ny*end_power))
        end_j.append(float(left_j))
        for name, cols in regions.items():
            region_e[name].append(float(np.sum(u[:, cols] * mass[cols])))
            totals[name] += float(src_sum[:, cols].sum())
            region_q[name].append(totals[name])

    observe()
    stride = steps//(len(times)-1)
    for step in range(1, steps+1):
        next_src, next_effective, next_end = loads(step*dt)
        rhs = explicit @ u.ravel() + (dt/2)*(effective + next_effective).ravel()
        updated = factor.solve(rhs).reshape(ny, nx)
        if step == 1 and on_first_step is not None:
            on_first_step(step, float(reference + updated[0, 0]))
        next_contact = coeff * (updated[:, mid-1] - updated[:, mid])
        contact_j += (dt/2)*float(np.sum(contact_power + next_contact))
        left_j += (dt/2)*ny*(end_power + next_end)
        sum_u += (dt/2)*(u + updated)
        src_sum += (dt/2)*(src + next_src)
        u, src, effective, end_power, contact_power = updated, next_src, next_effective, next_end, next_contact
        if step % stride == 0:
            observe()
            means.extend((reference + sum_u/(stride*dt)).ravel().tolist())
            sources.extend(src_sum.ravel().tolist())
            sum_u.fill(0.)
            src_sum.fill(0.)

    steady = solve_steady(mesh, thickness, k, np.zeros_like(u), reference, reference+delta)
    steady_left = (2*k_l*area/mesh.dx) * np.sum(steady[:, 0] - reference)
    steady_right = (2*k_r*area/mesh.dx) * np.sum(steady[:, -1] - (reference + delta))

    def series(values, unit):
        return quantity_array([len(times)], ["time"], values, unit)

    def ends(values, unit):
        return {name: series([sign*v for v in values], unit)
                for name, sign in (("left", 1), ("right", -1), ("bottom", 0), ("top", 0))}

    def cells(count, values, unit):
        return quantity_array([count, ny, nx], ["time", "y", "x"], values, unit)

    temperature = cells(len(times), field, "K")
    return {"schema": "ASC-S2-THERMAL-INTERFACE-RESULT-1", "status": "PASS",
            "operation": operation, "fixture": spec, "fixture_sha256": FIXTURE_SHA256,
            "empirical_validation": "NOT_RUN", "vertices": mesh.as_record(),
            "x_centers": quantity_array([nx], ["x"], x.tolist(), "m"),
            "y_centers": quantity_array([ny], ["y"], y.tolist(), "m"),
            "dt_s": dt, "completed_steps": steps, "times": series(times, "s"),
            "temperature": temperature, "temperature_sha256": binding(temperature),
            "interval_mean_temperature": cells(len(times)-1, means, "K"),
            "interval_source_heat": cells(len(times)-1, sources, "J"),
            "steady_temperature": quantity_array([ny, nx], ["y", "x"], steady.ravel().tolist(), "K"),
            "steady_left_out_W": float(steady_left), "steady_right_out_W": float(steady_right),
            "contact_temperature": quantity_array([len(times), ny], ["time", "y"], traces, "K"),
            "contact_power_left_to_right": quantity_array([len(times), ny], ["time", "y"], contacts, "W"),
            "contact_heat_left_to_right": series(heats, "J"), "contact_conductance_W_per_K": float(coeff),
            "boundary_power_out": ends(end_w, "W"), "cumulative_heat_out": ends(end_j, "J"),
            "material_energy": {name: series(values, "J") for name, values in region_e.items()},
            "cumulative_source_heat": {name: series(values, "J") for name, values in region_q.items()}}


def cancel_probe(on_step):
    """Start the registered coarse case and acknowledge its first computed lower-left cell."""
    return _compute("interface_space_1", on_first_step=on_step)


def run(operation):
    """Compute and independently verify one immutable finite-volume result partition."""
    from tools.verify_thermal_interface import verify

    result = _compute(operation)
    size = len(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii"))
    if size > result["fixture"]["limits"]["max_encoded_result_bytes"]:
        raise ValueError("registered interface result size")
    verify(result, operation)
    return result
