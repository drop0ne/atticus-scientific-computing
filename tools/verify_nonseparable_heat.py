"""Standard-library modal and local energy replay of the fixed two-material strip benchmark."""
import hashlib
import json
import math
from pathlib import Path

from asc.numerical_arrays import binding
from tools.verify_heat_rod import quantity, require

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "trials/nonseparable_heat_v1.json"
LENGTH, HEIGHT, THICKNESS = 1.0, 0.5, 0.025
K_LEFT, K_RIGHT = 50.0, 200.0
ALPHA = 0.0001
# x cosine order, y cosine order, initial coefficient (K), imposed rate (1/s)
MODES = ((2, 0, 5.0, 0.003), (1, 0, 3.0, 0.0015), (1, 1, 8.0, 0.002))


def _assert_close(value, expected, limit, label):
    require(type(value) is float and abs(value - expected) <= limit, label)


def _geometric_integral(ratio, steps, dt):
    """Trapezoidal integral of a geometric sequence starting at 1, in seconds."""
    if steps == 0:
        return 0.0
    if ratio == 1:
        return dt * steps
    return dt * (1 + ratio) / 2 * (-math.expm1(steps * math.log(ratio))) / (1 - ratio)


def _evolution(mode, nx, ny, dt, step):
    """Return continuum, spatially discrete and CN amplitudes plus CN amplitude/source integrals."""
    mx, my, amplitude, gamma = mode
    continuous = ALPHA * ((mx * math.pi / LENGTH)**2 + (my * math.pi / HEIGHT)**2)
    khx = 2 * math.sin(mx * math.pi / (2 * nx)) / (LENGTH / nx)
    khy = 2 * math.sin(my * math.pi / (2 * ny)) / (HEIGHT / ny)
    discrete = ALPHA * (khx**2 + khy**2)
    t = dt * step
    continuum = amplitude * math.exp(-gamma * t)
    difference = discrete - gamma
    convolution = -math.expm1(-difference * t) / difference if difference else t
    semi = amplitude * math.exp(-discrete * t) + (continuous - gamma) * continuum * convolution

    # CN advances this mode by g. Its forcing advances by r. These rates are
    # distinct and positive on every registered grid and time partition.
    half = discrete * dt / 2
    g = (1 - half) / (1 + half)
    r = math.exp(-gamma * dt)
    require(0 < g < 1 and g != r, "registered modal multipliers")
    drive = amplitude * (continuous - gamma) * dt * (1 + r) / (2 * (1 + half))
    weight = drive / (g - r)
    cn = (amplitude + weight) * g**step - weight * r**step
    integral = (amplitude + weight) * _geometric_integral(g, step, dt) - weight * _geometric_integral(r, step, dt)
    source_integral = amplitude * (continuous - gamma) * _geometric_integral(r, step, dt)
    return continuum, semi, cn, integral, source_integral


def _basis(nx, ny):
    """Exact-mode center samples; the discontinuous amplitude has continuous temperature and flux."""
    psi = [math.cos(2 * math.pi * (i + 0.5) / nx) for i in range(nx)]
    phi = [math.cos(math.pi * (i + 0.5) / nx) * (1.0 if i < nx // 2 else K_LEFT / K_RIGHT)
           for i in range(nx)]
    cosine = [math.cos(math.pi * (j + 0.5) / ny) for j in range(ny)]
    basis = [(psi[i], phi[i], phi[i] * cosine[j]) for j in range(ny) for i in range(nx)]
    return psi, phi, cosine, basis


def _combination(basis, amplitudes):
    return math.fsum(a * b for a, b in zip(basis, amplitudes, strict=True))


def _one_sided(field, psi, phi, start, base, area):
    """Fit the two known normal basis functions on one side using two observed cell centers."""
    i = start
    det = psi[i] * phi[i + 1] - psi[i + 1] * phi[i]
    first, second = field[i] - base, field[i + 1] - base
    psi_coeff = (first * phi[i + 1] - second * phi[i]) / det
    phi_coeff = (psi[i] * second - psi[i + 1] * first) / det
    return base - psi_coeff, area * K_LEFT * math.pi / LENGTH * phi_coeff


def _internal_faces(field, nx, ny, dx, dy):
    """Return all positive-x and positive-y powers derived from a row-major cell field in kelvin."""
    conductivities = [K_LEFT if i < nx // 2 else K_RIGHT for i in range(nx)]
    horizontal = [THICKNESS * dy / (dx / (2 * a) + dx / (2 * b))
                  for a, b in zip(conductivities, conductivities[1:])]
    vertical = [THICKNESS * dx * k / dy for k in conductivities]
    xf = []
    yf = [0.0] * nx
    for j in range(ny):
        row = field[j * nx:(j + 1) * nx]
        xf.extend([0.0, *(g * (a - b) for g, a, b in zip(horizontal, row[:-1], row[1:], strict=True)), 0.0])
        if j + 1 < ny:
            yf.extend(vertical[i] * (row[i] - field[(j+1)*nx+i]) for i in range(nx))
    yf.extend([0.0] * nx)
    return xf, yf


REGISTERED = "73d56b0de47d5d02bebb38c8ffebfaceab16e1dbc0355679397375673b6463f2"
RESULT_KEYS = {
    "schema", "status", "operation", "empirical_validation", "fixture", "fixture_sha256", "descriptor_sha256",
    "vertices", "x_centers", "y_centers", "times", "dt_s", "completed_steps", "temperature", "temperature_sha256",
    "interval_mean_temperature", "interval_source_heat", "contact_temperature", "contact_power_left_to_right",
    "contact_heat_left_to_right", "contact_conductance_W_per_K", "boundary_power_out", "cumulative_heat_out",
    "material_energy", "cumulative_source_heat",
}


def _registered():
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REGISTERED, "nonseparable preregistration")
    return json.loads(raw)


def _contact(sample, flux, heat, trace, nx, ny, psi, phi, cosine, discrete, integrated, t, limits):
    """Check both one-sided traces and the power and time integral on each ordered contact strip."""
    dx, dy = LENGTH / nx, HEIGHT / ny
    area = THICKNESS * dy
    scale = K_LEFT * math.pi / LENGTH * area
    density_scale = 11 * scale
    discrete_scale = 2 * K_LEFT * area * math.sin(math.pi / (2*nx)) / dx
    conductance = area / (dx/(2*K_LEFT) + dx/(2*K_RIGHT))
    middle = nx // 2
    midpoint_error = strip_error = cumulative_error = 0.0
    for j, eta in enumerate(cosine):
        values = sample[j*nx:(j+1)*nx]
        strip_w = flux[j]
        strip_j = heat[j]
        finite_w = discrete_scale * (discrete[1] + discrete[2]*eta)
        finite_j = discrete_scale * (integrated[1] + integrated[2]*eta)
        field_w = conductance * (values[middle-1] - values[middle])
        _assert_close(strip_w, finite_w, limits["power_W"], "ordered discrete contact power")
        _assert_close(strip_w, field_w, limits["power_W"], "contact from returned cell temperatures")
        _assert_close(strip_j, finite_j, limits["heat_J"], "ordered discrete strip heat")
        expected_trace = 293.15 - discrete[0] * math.cos(math.pi/nx)
        _assert_close(trace[j], expected_trace, limits["trace_K"], "interpolated contact trace")
        _assert_close(trace[j], values[middle-1] - field_w*dx/(2*K_LEFT*area),
                      limits["trace_K"], "contact trace from returned field")
        for start in (middle-2, middle):
            boundary_T, boundary_W = _one_sided(values, psi, phi, start, 293.15, area)
            _assert_close(boundary_T, 293.15-discrete[0], limits["trace_K"], "one-sided contact trace")
            _assert_close(boundary_W, scale*(discrete[1]+eta*discrete[2]), limits["power_W"],
                          "one-sided contact power")

        average_eta = ny/math.pi*(math.sin(math.pi*(j+1)/ny)-math.sin(math.pi*j/ny))
        mean = 3 * math.exp(-0.0015*t)
        wave = 8 * math.exp(-0.002*t)
        midpoint_error = max(midpoint_error, abs(strip_w-scale*(mean+wave*eta))/density_scale)
        strip_error = max(strip_error, abs(strip_w-scale*(mean+wave*average_eta))/density_scale)
        if t:
            mean_J = -3 * math.expm1(-0.0015*t) / 0.0015
            wave_J = -8 * math.expm1(-0.002*t) / 0.002
            cumulative_error = max(cumulative_error, abs(strip_j-scale*(mean_J+wave_J*average_eta))/(density_scale*t))
    require(min(flux) < 0 < max(flux), "tangential reversal of normal heat flow")
    return midpoint_error, strip_error, cumulative_error


def verify(result, operation=None):
    """Verify a bounded SI field against continuum, semi-discrete, CN, strip and cell budgets."""
    from tools.verify_thermal_interface import _grid, _traces
    spec = _registered()
    require(type(result) is dict and set(result) == RESULT_KEYS, "nonseparable result schema")
    op = result["operation"]
    require(type(op) is str and op in spec["operations"] and (operation is None or op == operation),
            "nonseparable partition identity")
    desc = spec["descriptor"]
    require(result["schema"] == "ASC-S2-NONSEPARABLE-HEAT-RESULT-1" and result["status"] == "PASS"
            and result["empirical_validation"] == "NOT_RUN" and result["fixture_sha256"] == REGISTERED
            and binding(result["fixture"]) == binding(spec) and result["descriptor_sha256"] == binding(desc),
            "registered nonseparable fixture or scope")
    index = spec["operations"][op]
    nx, ny = desc["meshes"][index]
    limits = desc["limits"]
    times = desc["time"]["observations_s"]
    steps = desc["time"]["step_counts"][index]
    dt = times[-1]/steps
    require(type(result["completed_steps"]) is int and result["completed_steps"] == steps and
            type(result["dt_s"]) is float and result["dt_s"] == dt and
            quantity(result, "times", [3], ["time"], "s") == times, "observation schedule")
    _grid(result, nx, ny)
    dx, dy = LENGTH/nx, HEIGHT/ny
    capacity = [(K_LEFT if i < nx//2 else K_RIGHT)/ALPHA * THICKNESS*dx*dy for i in range(nx)]
    area = THICKNESS*dy
    conductance = area/(dx/(2*K_LEFT) + dx/(2*K_RIGHT))
    _assert_close(result["contact_conductance_W_per_K"], conductance, 1e-12*conductance, "contact conductance")
    axes = ["time", "y", "x"]
    all_field = quantity(result, "temperature", [3,ny,nx], axes, "K")
    require(result["temperature_sha256"] == binding(result["temperature"]), "field digest")
    all_means = quantity(result, "interval_mean_temperature", [2,ny,nx], axes, "K")
    all_sources = quantity(result, "interval_source_heat", [2,ny,nx], axes, "J")
    strip = ["time","y"]
    contacts = quantity(result, "contact_power_left_to_right", [3,ny], strip, "W")
    strip_heats = quantity(result, "contact_heat_left_to_right", [3,ny], strip, "J")
    traces = quantity(result, "contact_temperature", [3,ny], strip, "K")
    sides = ("left","right","bottom","top")
    for name,unit,limit in (("boundary_power_out","W","power_W"),("cumulative_heat_out","J","heat_J")):
        for series in _traces(result, name, sides, unit).values():
            for value in series:
                _assert_close(value, 0.0, limits[limit], "exterior insulation")
    names = ("left", "right")
    energies = _traces(result, "material_energy", names, "J")
    source_totals = _traces(result, "cumulative_source_heat", names, "J")
    psi, phi, cosine, basis = _basis(nx,ny)
    errors = [0.0]*3
    face_errors = [0.0]*3
    cell_error = material_error = total_error = 0.0
    count = nx*ny
    cumulative = dict.fromkeys(names, 0.0)
    previous_inventory = previous_modal = previous_sample = None
    for obs, t in enumerate(times):
        sample = all_field[obs*count:(obs+1)*count]
        spectra = [_evolution(mode,nx,ny,dt,round(t/dt)) for mode in MODES]
        # Columns contain independent continuum, semi-discrete and CN amplitudes, then integrals.
        modal = list(zip(*spectra, strict=True))
        for pos, temperature in enumerate(sample):
            for m in range(3):
                exact = 293.15 + _combination(basis[pos], modal[m])
                errors[m] = max(errors[m], abs(temperature-exact))
        if obs == 0:
            require(errors[0] <= limits["initial_K"], "initial nonseparable field")
        sl = slice(obs*ny,(obs+1)*ny)
        fractions = _contact(sample, contacts[sl], strip_heats[sl], traces[sl], nx, ny,
                             psi, phi, cosine, modal[2], modal[3], t, limits)
        face_errors = [max(a,b) for a,b in zip(face_errors,fractions,strict=True)]
        inventories = {}
        for which,name in enumerate(names):
            columns = range(which*(nx//2), (which+1)*(nx//2))
            inventories[name] = math.fsum(capacity[i]*(sample[j*nx+i]-293.15) for j in range(ny) for i in columns)
            _assert_close(energies[name][obs], inventories[name], limits["material_balance_J"], "layer inventory")
        if obs:
            duration = t-times[obs-1]
            start = (obs-1)*count
            means = all_means[start:start+count]
            deposited = all_sources[start:start+count]
            xf, yf = _internal_faces(means, nx, ny, dx, dy)
            average = [(now-old)/duration for now,old in zip(modal[3],previous_modal[3],strict=True)]
            integrated_source = [now-old for now,old in zip(modal[4],previous_modal[4],strict=True)]
            for pos,mean in enumerate(means):
                j,i = divmod(pos,nx)
                _assert_close(mean, 293.15+_combination(basis[pos],average), limits["fully_discrete_K"],
                              "integrated cell temperature")
                _assert_close(deposited[pos], capacity[i]*_combination(basis[pos],integrated_source),
                              limits["cell_balance_J"], "integrated cell source")
                face = j*(nx+1)+i
                inbound = duration*(xf[face]-xf[face+1]+yf[pos]-yf[pos+nx])
                residual = capacity[i]*(sample[pos]-previous_sample[pos])-deposited[pos]-inbound
                cell_error = max(cell_error, abs(residual))
            contact_increment = [xf[j*(nx+1)+nx//2]*duration for j in range(ny)]
            for j,delta in enumerate(contact_increment):
                _assert_close(strip_heats[obs*ny+j]-strip_heats[(obs-1)*ny+j], delta,
                              limits["heat_J"], "interval field-derived strip heat")
            total_transfer = math.fsum(contact_increment)
            residuals = []
            for which,name in enumerate(names):
                columns = range(which*(nx//2), (which+1)*(nx//2))
                added = math.fsum(deposited[j*nx+i] for j in range(ny) for i in columns)
                cumulative[name] += added
                outward = total_transfer if which == 0 else -total_transfer
                residuals.append(inventories[name]-previous_inventory[name]-added+outward)
            material_error = max(material_error, *map(abs,residuals))
            total_error = max(total_error, abs(math.fsum(residuals)))
        for name in names:
            _assert_close(source_totals[name][obs], cumulative[name], limits["material_balance_J"],
                          "layer source heat")
        previous_inventory, previous_modal, previous_sample = inventories, modal, sample

    require(errors[2] <= limits["fully_discrete_K"], "fully discrete cell field")
    require(cell_error <= limits["cell_balance_J"] and material_error <= limits["material_balance_J"]
            and total_error <= limits["total_balance_J"], "cell, material or total heat balance")
    if index < 3:
        require(0 < errors[0] <= limits["space_max_continuum_K"][index] and
                errors[1] <= limits["space_time_error_fraction"]*errors[0], "space error or time contamination")
        require(max(face_errors) <= limits["space_strip_continuum_fraction"][index], "continuum per-strip limits")
    else:
        require(0 < errors[1] <= limits["time_max_semidiscrete_K"][index-3], "time error")
    size = len(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",",":")).encode("ascii"))
    require(size <= desc["outputs"]["max_result_bytes"], "nonseparable result ceiling")
    return {"status":"PASS", "operation":op, "field_values":len(all_field), "result_bytes":size,
            "max_continuum_K":errors[0], "max_semidiscrete_K":errors[1], "max_fully_discrete_K":errors[2],
            "strip_midpoint_fraction":face_errors[0], "strip_integral_fraction":face_errors[1],
            "strip_heat_fraction":face_errors[2], "max_cell_imbalance_J":cell_error,
            "max_material_imbalance_J":material_error, "max_total_imbalance_J":total_error,
            "final_contact_power_range_W":[min(contacts[-ny:]), max(contacts[-ny:])]}


def verify_study(results):
    """Replay all six partitions, requiring observed spatial and temporal orders within registration."""
    spec = _registered()
    require(type(results) is dict and set(results) == set(spec["operations"]), "complete nonseparable study")
    cases = {op:verify(result,op) for op,result in results.items()}
    orders = {}
    limits = spec["descriptor"]["limits"]
    for study,key in (("space","max_continuum_K"),("time","max_semidiscrete_K")):
        errors = [cases[f"nonsep_{study}_{level}"][key] for level in range(1,4)]
        lo,hi = limits[study+"_order"]
        orders[study] = [math.log2(a/b) for a,b in zip(errors,errors[1:])]
        require(all(lo <= v <= hi for v in orders[study]), study+" nonseparable refinement order")
    return {"status":"PASS", "cases":cases, "orders":orders, "empirical_validation":"NOT_RUN"}
