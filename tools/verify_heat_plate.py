"""Verify fixed plate partitions and complete spatial/temporal studies using scalar Python."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.numerical_arrays import binding
from tools.numerical_cycle import read
from tools.verify_heat_rod import quantity, require

FIXTURE = ROOT / "trials/heat_plate_v1.json"
FIXTURE_SHA256 = "7bad2101d64aa491214e97a77b56da881ffe541669148f15eab7ca8e881f303b"
FACES = ("left", "right", "bottom", "top")


def _topology(record, operator, nx, ny, lx, ly):
    width = nx + 1
    require(type(record) is dict and set(record) == {"intervals_xy", "spacing_xy_m", "x", "y", "boundaries"},
            "mesh identifiers")
    require(binding(record["intervals_xy"]) == binding([nx, ny])
            and binding(record["spacing_xy_m"]) == binding([lx/nx, ly/ny]), "mesh geometry")
    for axis, n, length in (("x", nx, lx), ("y", ny, ly)):
        coordinates = quantity(record, axis, [n + 1], [axis], "m")
        require(all(abs(x - j*length/n) <= 2e-15*length for j, x in enumerate(coordinates)), "node coordinates")
    # Enumerate every full-grid node, collecting each named boundary independently.
    faces = {name: [] for name in FACES}
    for node in range(width*(ny + 1)):
        j, i = divmod(node, width)
        for name, matches in zip(FACES, (i == 0, i == nx, j == 0, j == ny), strict=True):
            if matches:
                faces[name].append(node)
    normals = ([-1, 0], [1, 0], [0, -1], [0, 1])
    expected = {face: {"unit_normal_xy": normal, "node_indices": faces[face]}
                for face, normal in zip(FACES, normals, strict=True)}
    require(binding(record["boundaries"]) == binding(expected), "face indices or normals")

    entries = []
    mx, my = nx - 1, ny - 1
    sx, sy = (nx/lx)**2, (ny/ly)**2
    for row in range(mx * my):
        j, i = divmod(row, mx)
        for dj, di, weight in ((-1, 0, -sy), (0, -1, -sx), (0, 0, 2*(sx + sy)),
                               (0, 1, -sx), (1, 0, -sy)):
            if 0 <= i + di < mx and 0 <= j + dj < my:
                entries.append([row, (j + dj)*mx + i + di, weight])
    expected = {"shape": [mx*my, mx*my], "nnz": len(entries), "entries_sha256": binding(entries)}
    require(binding(operator) == binding(expected), "five-point topology or weights")


def _edge_powers(interior_value, nx, ny, dx, dy, k, thickness):
    """Independent signed edge sums on the interior adjacent nodes of a zero-excess boundary."""
    indices = {"left": [(j, 1) for j in range(1, ny)], "right": [(j, nx - 1) for j in range(1, ny)],
               "bottom": [(1, i) for i in range(1, nx)], "top": [(ny - 1, i) for i in range(1, nx)]}
    factors = {"left": dy/dx, "right": dy/dx, "bottom": dx/dy, "top": dx/dy}
    return {face: math.fsum(interior_value(j, i) for j, i in nodes)*k*thickness*factors[face]
            for face, nodes in indices.items()}


def verify(result, operation=None):
    """Check a single complete partition against its named fixture, one-step spectrum and SI budgets."""
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == FIXTURE_SHA256, "registered plate source")
    fixture = json.loads(raw)
    require(type(result) is dict and set(result) == {
        "schema", "status", "empirical_validation", "operation", "fixture", "fixture_sha256", "mesh",
        "operator", "face_probe_W", "times", "completed_steps", "dt_s", "temperature", "temperature_sha256",
        "stored_excess_energy", "boundary_power_out", "cumulative_heat_out"}, "plate result structure")
    op = result["operation"]
    require(type(op) is str and op in fixture["operations"] and (operation is None or op == operation),
            "registered partition identity")
    require(result["schema"] == "ASC-S2-PLATE-1-RESULT" and result["status"] == "PASS"
            and result["empirical_validation"] == "NOT_RUN" and result["fixture_sha256"] == FIXTURE_SHA256
            and binding(result["fixture"]) == binding(fixture), "plate specification or disposition")

    config = fixture["operations"][op]
    nx, ny = config["intervals_xy"]
    geometry = fixture["geometry"]
    lx, ly, depth = geometry["length_x_m"], geometry["length_y_m"], geometry["thickness_m"]
    dx, dy = lx/nx, ly/ny
    _topology(result["mesh"], result["operator"], nx, ny, lx, ly)
    material = fixture["material"]
    k = material["conductivity_W_m_K"]
    capacity = material["density_kg_m3"] * material["specific_heat_J_kg_K"]
    alpha = k/capacity
    times = fixture["observation_times_s"]
    count = len(times)
    steps = config["steps"]
    dt = times[-1]/steps
    require(type(result["completed_steps"]) is int and result["completed_steps"] == steps
            and type(result["dt_s"]) is float and result["dt_s"] == dt
            and quantity(result, "times", [count], ["time"], "s") == times, "time grid")
    field = quantity(result, "temperature", [count, ny + 1, nx + 1], ["time", "y", "x"], "K")
    require(result["temperature_sha256"] == binding(result["temperature"]), "field digest")
    energy = quantity(result, "stored_excess_energy", [count], ["time"], "J")
    for name in ("boundary_power_out", "cumulative_heat_out", "face_probe_W"):
        require(type(result[name]) is dict and set(result[name]) == set(FACES), "four distinct faces")
    power = {face: quantity(result["boundary_power_out"], face, [count], ["time"], "W") for face in FACES}
    heats = {face: quantity(result["cumulative_heat_out"], face, [count], ["time"], "J") for face in FACES}
    probe = _edge_powers(lambda j, i: 1 + i + j*(j + 1), nx, ny, dx, dy, k, depth)
    for face in FACES:
        observed = result["face_probe_W"][face]
        require(type(observed) is float and abs(observed - probe[face]) <= 1e-9, "oriented face probe")

    amplitude = fixture["initial_excess_amplitude_K"]
    reference = fixture["boundary_temperature_K"]
    width, height = nx + 1, ny + 1
    length = width * height
    limits = fixture["limits"]
    initial = [0.0] * length
    for j in range(1, ny):
        for i in range(1, nx):
            initial[j*width + i] = amplitude*math.sin(math.pi*i/nx)*math.sin(math.pi*j/ny)
    initial_power = _edge_powers(lambda j, i: initial[j*width+i], nx, ny, dx, dy, k, depth)
    exact_power = {"left": 2*k*depth*amplitude*ly/lx, "right": 2*k*depth*amplitude*ly/lx,
                   "bottom": 2*k*depth*amplitude*lx/ly, "top": 2*k*depth*amplitude*lx/ly}
    beta = alpha*math.pi**2*(1/lx**2 + 1/ly**2)
    mesh_beta = 4*alpha*((math.sin(math.pi/(2*nx))/dx)**2 + (math.sin(math.pi/(2*ny))/dy)**2)
    r = dt*mesh_beta/2
    g = (1-r)/(1+r)
    errors = [0.0]*3
    balance_error = face_power_error = face_heat_error = continuum_face_fraction = 0.0
    inventories = []
    for ti, t in enumerate(times):
        step = round(t/dt)
        require(step*dt == t, "invalid observation")
        factors = [math.exp(-beta*t), math.exp(-mesh_beta*t), g**step]
        sample = field[ti*length:(ti + 1)*length]
        for node, temp in enumerate(sample):
            j, i = divmod(node, width)
            if i in (0, nx) or j in (0, ny):
                require(temp == reference, "fixed edge temperature")
            for m, factor in enumerate(factors):
                errors[m] = max(errors[m], abs(temp - (reference + initial[node]*factor)))
        if ti == 0:
            require(errors[0] <= limits["initial_error_K"], "initial product sine")
        actual_energy = capacity*depth*dx*dy*math.fsum(v - reference for v in sample)
        require(abs(actual_energy - energy[ti]) <= limits["energy_error_J"], "stored internal energy")
        inventories.append(actual_energy)
        discrete_integral = dt*(1+g)/2*(1-g**step)/(1-g)
        for face in FACES:
            face_power_error = max(face_power_error, abs(power[face][ti] - initial_power[face]*factors[2]))
            face_heat_error = max(face_heat_error, abs(heats[face][ti] - initial_power[face]*discrete_integral))
            continuum_face_fraction = max(continuum_face_fraction,
                abs(power[face][ti]/exact_power[face] - factors[0]))
            if t:
                continuum_face_fraction = max(continuum_face_fraction,
                    abs(heats[face][ti]/exact_power[face] + math.expm1(-beta*t)/beta)/t)
            else:
                require(heats[face][0] == 0.0, "initial integrated heat")
        if ti:
            outward_J = math.fsum(heats[face][ti] - heats[face][ti - 1] for face in FACES)
            balance_error = max(balance_error, abs(inventories[ti] - inventories[ti-1] + outward_J))
    require(errors[2] <= limits["fully_discrete_error_K"], "fully discrete field")
    require(face_power_error <= limits["face_power_error_W"], "individual outward power")
    require(face_heat_error <= limits["face_heat_error_J"], "individual integrated heat")
    require(balance_error <= limits["interval_balance_J"], "interval balance")
    if op.startswith("plate_space_"):
        require(0 < errors[0] < config["max_error_K"] and
                errors[1] < errors[0] * limits["space_study_time_error_fraction"], "spatial error threshold")
        require(continuum_face_fraction < limits["space_study_continuum_face_fraction"][int(op[-1])-1],
                "continuum per-face power or integral")
    else:
        require(0 < errors[1] < config["max_error_K"], "temporal error threshold")
    result_bytes = len(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii"))
    return {"status": "PASS", "operation": op, "field_values": len(field), "result_bytes": result_bytes,
            "raw_field_bytes": 8*len(field), "max_continuum_K": errors[0], "max_semidiscrete_K": errors[1],
            "max_fully_discrete_K": errors[2], "max_face_power_error_W": face_power_error,
            "max_face_heat_error_J": face_heat_error, "max_balance_J": balance_error,
            "max_continuum_face_fraction": continuum_face_fraction}


def verify_study(results):
    """Replay all six request-bound partitions, then check both observed orders in each refinement."""
    fixture = json.loads(FIXTURE.read_bytes())
    require(type(results) is dict and set(results) == set(fixture["operations"]), "complete six-part study")
    rows = {op: verify(result, op) for op, result in results.items()}
    orders = {}
    lo, hi = fixture["limits"]["order_interval"]
    for study, key in (("space", "max_continuum_K"), ("time", "max_semidiscrete_K")):
        errors = [rows[f"plate_{study}_{level}"][key] for level in (1, 2, 3)]
        orders[study] = [math.log2(a/b) for a, b in zip(errors, errors[1:])]
        require(all(lo <= order <= hi for order in orders[study]), study + " convergence order")
    return {"status": "PASS", "cases": rows, "orders": orders, "empirical_validation": "NOT_RUN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", type=Path)
    parser.add_argument("--operation")
    args = parser.parse_args()
    try:
        require(args.path.stat().st_size <= 65536, "plate partition size")
        print(json.dumps(verify(read(args.path), args.operation), sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError) as exc:
        parser.exit(1, str(exc) + "\n")
