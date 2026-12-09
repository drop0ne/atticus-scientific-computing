"""Scalar, offline verification for the seven fixed thermal selectors and first-step control."""
from functools import lru_cache
import json
import math
from pathlib import Path

from asc.numerical_arrays import binding, unpack_quantity
from asc.registered_results import check_result_shape, checked_json

TRIALS = Path(__file__).resolve().parents[1] / "trials"
REGISTRATION = {
    "unequal_diffusivity_v1.json": (4257, "7710a4627ada2d2083b8674f9d60dd73163faf0eab5124c2c22adc91c10cb11f"),
    "unequal_diffusivity_reference_v1.json": (331397, "80583944445fccfb16fafc425169c633cb68a71bd04cb1d1416c89113719f069"),
    "unequal_diffusivity_aux_reference_v1.json": (138803, "3551abd49996a064936e871b0c7bad339361feacf2338323b2589892739b9ab1"),
    "unequal_equal_control_r38_capture.json": (21697, "0288529f4ac06cd59734511bedfddef8a5e40ce79e85ef24aaaadbb0e1241e45"),
    "unequal_cancel_reference_v1.json": (8998, "fda607cb2d27f16cd9a7113e3a6e8a0355c031753b9cdf07ca3681f81360761c"),
}
FIXTURE = "unequal_diffusivity_v1.json"
VALUE_TOLERANCES = {
    "temperature": "fully_discrete_K", "interval_mean_temperature": "interval_mean_K",
    "interval_source_heat": "heat_J", "contact_temperature": "trace_K",
    "contact_power_left_to_right": "power_W", "contact_heat_left_to_right": "heat_J",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@lru_cache(maxsize=len(REGISTRATION))
def _registered(name):
    size, digest = REGISTRATION[name]
    return checked_json(TRIALS / name, size, digest)


def _max_error(a, b):
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def _compare_array(actual, expected, tolerance, name):
    layout, values = unpack_quantity(actual, expected["axes"], expected["units"])
    require(layout == expected["shape"] and _max_error(values, expected["values"]) <= tolerance, name)
    return len(values)


def _compare_observables(result, reference, limits):
    """Compare all SI quantities, grid topology, schedule and oriented face conductance."""
    require(binding(result["vertices"]) == binding(reference["vertices"]), "thermal grid topology")
    require(result["completed_steps"] == reference["completed_steps"] and
            result["dt_s"] == reference["dt_s"], "thermal schedule")
    require(abs(result["contact_conductance_W_per_K"] - reference["contact_conductance_W_per_K"])
            <= 1e-12, "series conductance")
    count = 0
    for name in ("times", "x_centers", "y_centers"):
        count += _compare_array(result[name], reference[name], 0.0, name)
    for name, key in VALUE_TOLERANCES.items():
        count += _compare_array(result[name], reference[name], limits[key], name)
    for name in ("boundary_power_out", "cumulative_heat_out", "material_energy", "cumulative_source_heat"):
        tolerance = limits["material_balance_J"] if name in ("material_energy", "cumulative_source_heat") else 0.0
        require(result[name].keys() == reference[name].keys(), "oriented thermal side identity")
        for side, reference_series in reference[name].items():
            count += _compare_array(result[name][side], reference_series, tolerance, name + "." + side)
    return count


def _energy_balance(result, aux, nx, ny, limits):
    """Recover signed face transfers from interval means and inventories from absolute cell fields."""
    dx, dy, depth = 1 / nx, 0.5 / ny, 0.025
    area = depth * dy
    cut = nx // 2
    k = [50.0] * cut + [200.0] * (nx - cut)
    c = [5e5] * cut + [float(aux["right_capacity"])] * (nx - cut)
    mass = [value * area * dx for value in c]
    gx = [area / (dx / (2 * a) + dx / (2 * b)) for a, b in zip(k, k[1:])]
    conductance = gx[cut - 1]
    require(abs(result["contact_conductance_W_per_K"] - conductance) <= 1e-12, "harmonic contact conductance")
    cells = nx * ny
    field = result["temperature"]["values"]
    mean = result["interval_mean_temperature"]["values"]
    source = result["interval_source_heat"]["values"]
    powers = result["contact_power_left_to_right"]["values"]
    heat = result["contact_heat_left_to_right"]["values"]
    trace = result["contact_temperature"]["values"]
    times = result["times"]["values"]
    maxima = dict.fromkeys(("cell_balance_J", "material_balance_J", "total_balance_J"), 0.0)
    regions = (("left", range(cut), 1), ("right", range(cut, nx), -1))
    for obs, time in enumerate(times):
        start = obs * cells
        for row in range(ny):
            i = start + row * nx + cut
            power = conductance * (field[i - 1] - field[i])
            j = obs * ny + row
            require(abs(powers[j] - power) <= limits["power_W"], "oriented strip power from field")
            for value in (field[i - 1] - power * dx / (2 * k[cut - 1] * area),
                          field[i] + power * dx / (2 * k[cut] * area)):
                require(abs(trace[j] - value) <= limits["trace_K"], "contact trace from both sides")
        for side, columns, sign in regions:
            inventory = math.fsum(mass[i] * (field[start + j * nx + i] - 293.15)
                                  for j in range(ny) for i in columns)
            require(abs(inventory - result["material_energy"][side]["values"][obs]) <= limits["material_balance_J"],
                    "material energy from field")
        if obs == 0:
            require(all(v == 0.0 for v in heat[:ny]), "initial cumulative strip heat")
            continue
        prior = start - cells
        interval = time - times[obs - 1]
        net = [0.0] * cells
        for j in range(ny):
            for i in range(nx):
                p = j * nx + i
                if i + 1 < nx:
                    transfer = interval * gx[i] * (mean[prior + p] - mean[prior + p + 1])
                    net[p] -= transfer
                    net[p + 1] += transfer
                    if i == cut - 1:
                        strip = obs * ny + j
                        require(abs(heat[strip] - heat[strip - ny] - transfer) <= limits["heat_J"],
                                "strip heat from interval mean")
                if j + 1 < ny:
                    transfer = interval * depth * dx * k[i] / dy * (mean[prior + p] - mean[prior + p + nx])
                    net[p] -= transfer
                    net[p + nx] += transfer
        residual = [mass[p % nx] * (field[start + p] - field[prior + p]) - source[prior + p] - net[p]
                    for p in range(cells)]
        maxima["cell_balance_J"] = max(maxima["cell_balance_J"], max(map(abs, residual)))
        exchanged = math.fsum(heat[obs * ny + j] - heat[(obs - 1) * ny + j] for j in range(ny))
        layer_residuals = []
        for side, columns, sign in regions:
            added = math.fsum(source[prior + j * nx + i] for j in range(ny) for i in columns)
            recorded = result["cumulative_source_heat"][side]["values"]
            require(abs(recorded[obs] - recorded[obs - 1] - added) <= limits["material_balance_J"],
                    "layer source from cell deposits")
            stored = result["material_energy"][side]["values"]
            layer_residuals.append(stored[obs] - stored[obs - 1] - added + sign * exchanged)
        maxima["material_balance_J"] = max(maxima["material_balance_J"], *map(abs, layer_residuals))
        maxima["total_balance_J"] = max(maxima["total_balance_J"], abs(math.fsum(layer_residuals)))
    for name, maximum in maxima.items():
        require(maximum <= limits[name], name)
    return maxima


def _trace_diagnostics(result, reference, aux, nx, ny, level, limits):
    """Extrapolate independent one-sided traces and signed powers from actual adjacent temperatures."""
    field = result["temperature"]["values"]
    discrete = reference["temperature"]["values"]
    powers = result["contact_power_left_to_right"]["values"]
    heats = result["contact_heat_left_to_right"]["values"]
    dx, dy, area = 1 / nx, 0.5 / ny, 0.025 * 0.5 / ny
    norm = area * 50 * math.pi * 11
    linear_t = linear_gradient = quadratic_t = jump = quad_gradient = 0.0
    midpoint_err = strip_err = heat_err = 0.0
    for obs, time in enumerate(result["times"]["values"]):
        continuum_t = 293.15 - 5 * math.exp(-0.003 * time)
        for j in range(ny):
            strip = obs * ny + j
            pstar = area * 50 * math.pi * (3 * math.exp(-0.0015 * time) +
                    8 * math.exp(-0.002 * time) * math.cos(math.pi * (j + 0.5) / ny))
            midpoint_err = max(midpoint_err, abs(powers[strip] - pstar) / norm)
            strip_err = max(strip_err, abs(powers[strip] - aux["continuum_strip_power_W"][obs][j]) / norm)
            if time:
                heat_err = max(heat_err, abs(heats[strip] - aux["continuum_strip_heat_J"][obs][j]) / (norm * time))
            contact = (obs * ny + j) * nx + nx // 2
            traces = []
            for n, step, conductivity in ((contact - 1, -1, 50.0), (contact, 1, 200.0)):
                near, middle = field[n], field[n + step]
                pscale = -area * conductivity * step / dx
                lt, lp = (3 * near - middle) / 2, pscale * (middle - near)
                a, b = discrete[n], discrete[n + step]
                require(abs(lt - (3 * a - b) / 2) <= limits["trace_K"] and
                        abs(lp - pscale * (b - a)) <= limits["power_W"], "one-sided discrete linear trace")
                linear_t = max(linear_t, abs(lt - continuum_t))
                linear_gradient = max(linear_gradient, abs(lp - pstar) / norm)
                if nx >= 8:
                    far, c = field[n + 2 * step], discrete[n + 2 * step]
                    qt, qp = (15 * near - 10 * middle + 3 * far) / 8, pscale * (-2 * near + 3 * middle - far)
                    require(abs(qt - (15 * a - 10 * b + 3 * c) / 8) <= limits["trace_K"] and
                            abs(qp - pscale * (-2 * a + 3 * b - c)) <= limits["power_W"],
                            "one-sided discrete quadratic trace")
                    traces.append(qt)
                    quadratic_t = max(quadratic_t, abs(qt - continuum_t))
                    quad_gradient = max(quad_gradient, abs(qp - pstar) / norm)
            if traces:
                jump = max(jump, abs(traces[0] - traces[1]))
    require(linear_t <= limits["linear_trace_continuum_K"][level] and
            linear_gradient <= limits["linear_gradient_normalized"][level], "linear continuum diagnostics")
    if result["operation"].startswith("unequal_space_"):
        require(max(midpoint_err, strip_err, heat_err) <= limits["space_strip_continuum_fraction"][level],
                "normalized continuum strip errors")
    quadratic = "NOT_APPLICABLE"
    if nx >= 8:
        n = 0 if nx == 8 else 1
        require(quadratic_t <= limits["quadratic_trace_K"][n] and jump <= limits["quadratic_jump_K"][n] and
                quad_gradient <= limits["quadratic_gradient_normalized"][n], "quadratic continuum diagnostics")
        quadratic = {"trace_K": quadratic_t, "jump_K": jump, "normalized_gradient": quad_gradient}
    return {"linear_trace_K": linear_t, "linear_normalized_gradient": linear_gradient,
            "quadratic": quadratic, "midpoint_fraction": midpoint_err, "strip_fraction": strip_err,
            "integrated_strip_fraction": heat_err}


def verify(result, operation=None):
    """Validate one measured result against the registered coupled reference and local conservation."""
    require(type(result) is dict and type(result.get("operation")) is str, "thermal operation type")
    op = result["operation"]
    spec = _registered(FIXTURE)
    require(op in spec["operations"] and (operation is None or operation == op), "fixed thermal operation")
    check_result_shape(result, op)
    size = len(json.dumps(result, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii"))
    require(size <= spec["max_compact_result_bytes"], "thermal result byte ceiling")
    entry = spec["operations"][op]
    desc = spec[entry["descriptor"]]
    idx = entry["index"]
    nx, ny = desc["meshes"][idx]
    limits = spec["descriptor"]["limits"]
    require(result["schema"] == spec["result_schema"] and result["status"] == "PASS" and
            result["empirical_validation"] == "NOT_RUN" and result["fixture_id"] == spec["id"] and
            result["fixture_sha256"] == REGISTRATION[FIXTURE][1] and result["descriptor_sha256"] == binding(desc) and
            result["descriptor_schema"] == desc["schema"] and result["temperature_sha256"] == binding(result["temperature"]),
            "thermal registration or field digest")
    reference = _registered("unequal_diffusivity_reference_v1.json")["cases"][op]
    aux = _registered("unequal_diffusivity_aux_reference_v1.json")["cases"][op]
    require(aux["grid_xy"] == [nx, ny] and aux["steps"] == desc["time"]["step_counts"][idx] and
            float(aux["right_capacity"]) == desc["materials"][1]["volumetric_capacity_J_m3_K"], "thermal reference identity")
    compared = _compare_observables(result, reference, limits)
    field = result["temperature"]["values"]
    require(_max_error(field[:nx * ny], aux["continuum_temperature_K"][0]) <= limits["initial_K"], "thermal initial field")
    e = _max_error(field, (v for obs in aux["continuum_temperature_K"] for v in obs))
    et = _max_error(field, (v for obs in aux["semidiscrete_temperature_K"] for v in obs))
    summary = {"operation": op, "status": "PASS", "result_bytes": size, "fully_discrete_comparisons": compared,
               "fully_discrete_K": _max_error(field, reference["temperature"]["values"]),
               "continuum_K": e, "semidiscrete_K": et, **_energy_balance(result, aux, nx, ny, limits)}
    if op == "unequal_equal_control":
        old = _registered("unequal_equal_control_r38_capture.json")["result"]
        require(old["operation"] == "nonsep_space_2" and binding(old["fixture"]["descriptor"]) == binding(desc) and
                old["descriptor_sha256"] == result["descriptor_sha256"], "original R38 equal control identity")
        summary["r38_comparisons"] = _compare_observables(result, old, limits)
        require(summary["r38_comparisons"] == 575, "R38 comparison inventory")
    else:
        level = idx if idx < 3 else 2
        if idx < 3:
            require(0 < e <= limits["space_max_continuum_K"][idx] and
                    et <= limits["space_time_error_fraction"] * e, "spatial error or temporal contamination")
        else:
            require(0 < et <= limits["time_max_semidiscrete_K"][idx - 3], "temporal error")
        summary["traces"] = _trace_diagnostics(result, reference, aux, nx, ny, level, limits)
        if op == "unequal_space_3":
            actual = result["contact_power_left_to_right"]["values"][-ny:]
            expected = reference["contact_power_left_to_right"]["values"][-ny:]
            require(min(actual) < 0 < max(actual) and all(a * b > 0 for a, b in zip(actual, expected, strict=True)),
                    "finest signed strip locations")
            summary["negative_terminal_strips"] = [j for j, power in enumerate(actual) if power < 0]
    return summary


def verify_study(results):
    """Require all six unequal refinements, their observed orders and the equal control."""
    spec = _registered(FIXTURE)
    require(type(results) is dict and set(results) == set(spec["operations"]), "complete thermal selector inventory")
    cases = {op: verify(results[op], op) for op in spec["operations"]}
    orders = {}
    for study, error in (("space", "continuum_K"), ("time", "semidiscrete_K")):
        values = [cases[f"unequal_{study}_{level}"][error] for level in (1, 2, 3)]
        orders[study] = [math.log2(a / b) for a, b in zip(values, values[1:])]
        low, high = spec["descriptor"]["limits"][study + "_order"]
        require(all(low <= v <= high for v in orders[study]), "observed " + study + " order")
    return {"status": "PASS", "cases": cases, "orders": orders, "empirical_validation": "NOT_RUN"}


def check_cancel_sample(observation):
    """Check actual completed step, absolute time, all 16 temperatures and all four ordered signed powers."""
    contract = _registered("unequal_cancel_reference_v1.json")
    fields = contract["fixed_observation_fields"]
    require(type(observation) is dict and set(observation) == set(fields) | {"temperature", "contact_power_left_to_right"},
            "thermal first-step observation fields")
    require(binding({k: observation[k] for k in fields}) == binding(fields), "thermal first-step binding")
    for key, ref, shape, axes, units, tolerance in (
        ("temperature", "temperature_K", [4, 4], ["y", "x"], "K", "temperature_K"),
        ("contact_power_left_to_right", "strip_power_W", [4], ["y"], "W", "power_W"),
    ):
        layout, values = unpack_quantity(observation[key], axes, units)
        require(layout == shape and _max_error(values, contract["reference_binary64"][ref]) <= contract["tolerances"][tolerance],
                "thermal first-step " + key)
