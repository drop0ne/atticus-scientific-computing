"""Fixed conservative transient heat field with a tangentially varying signed contact flux."""
import hashlib
import json
import math
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.spatial_mesh import RectangularMesh
from asc.thermal_descriptor import validate
from trials.thermal_interface import assemble_conduction, face_conductance

FIXTURE = Path(__file__).with_name("nonseparable_heat_v1.json")
REGISTERED = "73d56b0de47d5d02bebb38c8ffebfaceab16e1dbc0355679397375673b6463f2"


def _sample_modes(descriptor, mesh, x, y, k, capacity):
    """Centre-sampled initial K fields, continuum source coefficients (K/s), and decay rates."""
    import numpy as np

    initial = []
    source = []
    decays = []
    for mode in descriptor["model"]["modes"]:
        wx = math.pi * mode["x_harmonic"] / mesh.length_x
        wy = math.pi * mode["y_harmonic"] / mesh.length_y
        values = mode["left_amplitude_K"] * np.cos(wy*y[:, None]) * np.cos(wx*x)
        if mode["contact_scaling"] == "INVERSE_CONDUCTIVITY":
            values *= k[0]/k
        gamma = mode["decay_rate_per_s"]
        initial.append(values)
        source.append(values * ((k/capacity) * (wx*wx + wy*wy) - gamma))
        decays.append(gamma)
    return np.asarray(initial), np.asarray(source), np.asarray(decays)


def cell_observables(d, case, first_step=None):
    """Solve the full 2D cell balance and integrate signed contact heat at every internal timestep."""
    import numpy as np
    from scipy.sparse import diags_array
    from scipy.sparse.linalg import splu

    geometry = d["geometry"]
    nx, ny = d["meshes"][case]
    mesh = RectangularMesh(geometry["length_x_m"], geometry["length_y_m"], nx, ny)
    depth = geometry["thickness_m"]
    cut = round(geometry["interface_x_m"]/mesh.dx)
    area = depth * mesh.dy
    x = (np.arange(nx) + 0.5)*mesh.dx
    y = (np.arange(ny) + 0.5)*mesh.dy
    left, right = d["materials"]
    column_left = np.arange(nx) < cut
    k = np.where(column_left, left["conductivity_W_m_K"], right["conductivity_W_m_K"])
    capacity = np.where(column_left, left["volumetric_capacity_J_m3_K"], right["volumetric_capacity_J_m3_K"])
    cell_capacity = area * mesh.dx * capacity
    conductance = face_conductance(area, mesh.dx/2, k[cut-1], mesh.dx/2, k[cut])
    mode_fields, source_rates, decays = _sample_modes(d, mesh, x, y, k, capacity)
    modes_W = cell_capacity * source_rates
    times = d["time"]["observations_s"]
    steps = d["time"]["step_counts"][case]
    dt = times[-1]/steps
    sample_steps = {round(t/dt) for t in times}
    mass = diags_array(np.tile(cell_capacity, ny), format="csr")
    diffusion = assemble_conduction(mesh, depth, k)
    solve = splu((mass + dt/2 * diffusion).tocsc()).solve
    right_matrix = mass - dt/2 * diffusion
    reference = d["model"]["reference_K"]
    u = mode_fields.sum(axis=0)
    src = modes_W.sum(axis=0)
    power = conductance * (u[:, cut-1] - u[:, cut])
    strip_heat = np.zeros(ny)
    interval_source = np.zeros_like(u)
    interval_u = np.zeros_like(u)
    fields, means, source_heats, traces, contact_w, contact_j = [], [], [], [], [], []
    regions = {"left": slice(None, cut), "right": slice(cut, None)}
    energies = {side: [] for side in regions}
    region_source = {side: [] for side in regions}
    last_time = 0.
    for step in range(steps + 1):
        time = step*dt
        if step:
            next_src = (np.exp(-decays*time)[:, None, None] * modes_W).sum(axis=0)
            added = dt/2*(src + next_src)
            updated = solve(right_matrix @ u.ravel() + added.ravel()).reshape(ny, nx)
            next_power = conductance*(updated[:, cut-1] - updated[:, cut])
            interval_source += added
            interval_u += dt/2*(u + updated)
            strip_heat += dt/2*(power + next_power)
            u, src, power = updated, next_src, next_power
            if step == 1 and first_step is not None:
                first_step(time, reference + u, power)
        if step in sample_steps:
            fields.extend((reference + u).ravel().tolist())
            contact_w.extend(power.tolist())
            contact_j.extend(strip_heat.tolist())
            traces.extend((reference + u[:, cut-1] - power*mesh.dx/(2*k[cut-1]*area)).tolist())
            for side, cols in regions.items():
                energies[side].append(float((u[:, cols]*cell_capacity[cols]).sum()))
                previous = region_source[side][-1] if region_source[side] else 0.
                region_source[side].append(previous + float(interval_source[:, cols].sum()))
            if step:
                means.extend((reference + interval_u/(time-last_time)).ravel().tolist())
                source_heats.extend(interval_source.ravel().tolist())
            interval_u.fill(0.)
            interval_source.fill(0.)
            last_time = time

    count = len(times)
    def series(values, unit):
        return quantity_array([count], ["time"], values, unit)
    def cells(values, samples, unit):
        return quantity_array([samples, ny, nx], ["time","y","x"], values, unit)
    def strip(values, unit):
        return quantity_array([count,ny], ["time","y"], values, unit)
    temperature = cells(fields, count, "K")
    sides = ("left", "right", "bottom", "top")
    return {
        "vertices": mesh.as_record(),
        "x_centers": quantity_array([nx], ["x"], x.tolist(), "m"),
        "y_centers": quantity_array([ny], ["y"], y.tolist(), "m"),
        "times": series(times, "s"), "dt_s": dt, "completed_steps": steps,
        "temperature": temperature, "temperature_sha256": binding(temperature),
        "interval_mean_temperature": cells(means, count-1, "K"),
        "interval_source_heat": cells(source_heats, count-1, "J"),
        "contact_conductance_W_per_K": float(conductance), "contact_temperature": strip(traces, "K"),
        "contact_power_left_to_right": strip(contact_w, "W"), "contact_heat_left_to_right": strip(contact_j, "J"),
        "boundary_power_out": {side: series([0.]*count,"W") for side in sides},
        "cumulative_heat_out": {side: series([0.]*count,"J") for side in sides},
        "material_energy": {side: series(values,"J") for side,values in energies.items()},
        "cumulative_source_heat": {side: series(values,"J") for side,values in region_source.items()},
    }


def run(operation):
    """Run only the registered named space/time partition, bound its bytes and verify the result."""
    from tools.verify_nonseparable_heat import verify

    raw = FIXTURE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != REGISTERED:
        raise ValueError("nonseparable heat registration")
    spec = json.loads(raw)
    if type(operation) is not str or operation not in spec["operations"]:
        raise ValueError("unknown nonseparable partition")
    descriptor_hash = validate(spec["descriptor"])
    result = {
        "schema": "ASC-S2-NONSEPARABLE-HEAT-RESULT-1", "operation": operation, "status": "PASS",
        "empirical_validation": "NOT_RUN", "fixture": spec, "fixture_sha256": REGISTERED,
        "descriptor_sha256": descriptor_hash,
        **cell_observables(spec["descriptor"], spec["operations"][operation]),
    }
    size = len(json.dumps(result, sort_keys=True, separators=(",",":"), allow_nan=False).encode("ascii"))
    if size > spec["descriptor"]["outputs"]["max_result_bytes"]:
        raise ValueError("nonseparable partition exceeds registered quota")
    verify(result, operation)
    return result
