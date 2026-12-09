"""Independent checks for fixed, positive-x, face-aligned thermal rod captures."""
from functools import lru_cache
import math
from pathlib import Path

from asc.contracts import fields, require
from asc.numerical_arrays import binding, unpack_quantity
from asc.registered_results import canonical, checked_json

TRIALS = Path(__file__).resolve().parents[1] / "trials"
STEADY_SHA = "4b1274f91878c6284d46b3cf626b17721c4d8157ded115fe1f11557764671b21"
REFERENCE_SHA = "4d174756adc084873691bf4a233cd8c1b71bfd90bd8d29b9549b1994a229251d"
COMMON = {"schema", "operation", "status", "scope", "empirical_validation",
          "fixture_sha256", "descriptor_sha256", "temperature_sha256", "faces", "centers",
          "cell_region", "temperature", "face_power", "interface_temperature"}


def _values(result, key, unit, axes, shape):
    actual, values = unpack_quantity(result[key], axes, unit)
    require(actual == shape, "unexpected shape: " + key)
    return values


def _compare(observed, expected, tolerance, name):
    error = max(abs(x - y) for x, y in zip(observed, expected, strict=True))
    require(error <= tolerance, f"{name} exceeds registered tolerance")
    return error


def _metadata(result, operation, fixture, fixture_sha, descriptor):
    require(result["operation"] == operation and result["status"] == "PASS" and
            result["schema"] == fixture["result_schema"] and result["scope"] == "FIXED_SYNTHETIC_ONLY" and
            result["empirical_validation"] == "NOT_RUN" and result["fixture_sha256"] == fixture_sha and
            result["descriptor_sha256"] == binding(descriptor) and
            result["temperature_sha256"] == binding(result["temperature"]), "thermal result binding")
    require(len(canonical(result)) <= descriptor["budgets"]["max_result_bytes"], "thermal result size")


def _steady(result):
    fixture = checked_json(TRIALS/"layered_thermal_v1.json", 2077, STEADY_SHA)
    reference = checked_json(TRIALS/"layered_steady_reference_v1.json", 1525, REFERENCE_SHA)
    descriptor, limits = fixture["descriptor"], fixture["limits"]
    fields(result, COMMON | {"thermal_resistance_K_W", "boundary_power_out", "cell_source", "material_source"})
    _metadata(result, "layered_steady", fixture, STEADY_SHA, descriptor)
    expected_faces = descriptor["geometry"]["faces_m"]
    n = len(expected_faces) - 1
    faces = _values(result, "faces", "m", ["x"], [n+1])
    centers = _values(result, "centers", "m", ["x"], [n])
    temperature = _values(result, "temperature", "K", ["x"], [n])
    power = _values(result, "face_power", "W", ["x"], [n+1])
    interfaces = _values(result, "interface_temperature", "K", ["component"], [2])
    outward = _values(result, "boundary_power_out", "W", ["component"], [2])
    cell_source = _values(result, "cell_source", "W", ["x"], [n])
    region_source = _values(result, "material_source", "W", ["component"], [3])
    region = [0, 0, 1, 1, 2, 2]
    require(type(result["cell_region"]) is list and result["cell_region"] == region and
            all(type(x) is int for x in result["cell_region"]), "cell material identity")
    require(type(result["thermal_resistance_K_W"]) is float and
            abs(result["thermal_resistance_K_W"] - reference["resistance_K_W"]["binary64"]) <= limits["resistance_K_W"],
            "full rod resistance")
    _compare(faces, expected_faces, limits["coordinate_m"], "ordered face locations")
    _compare(centers, [r["binary64"] for r in reference["centers_m"]], limits["coordinate_m"], "cell centers")
    temperature_error = _compare(temperature, [r["binary64"] for r in reference["temperature_K"]],
                                 limits["temperature_K"], "closed-form cell temperatures")
    signed = reference["x_power_W"]["binary64"]
    power_error = _compare(power, [signed] * (n+1), limits["power_W"], "signed face powers")
    _compare(outward, [-power[0], power[-1]], limits["power_W"], "exterior signs")
    _compare(interfaces, [r["binary64"] for r in reference["interface_temperature_K"]],
             limits["temperature_K"], "closed-form interface temperatures")
    area = descriptor["geometry"]["area_m2"]
    k = [descriptor["regions"][j]["k_W_m_K"] for j in region]
    for index, face in enumerate((2, 4)):
        left_trace = temperature[face-1] - power[face]*(faces[face]-centers[face-1])/(area*k[face-1])
        right_trace = temperature[face] + power[face]*(centers[face]-faces[face])/(area*k[face])
        _compare((left_trace, right_trace), (interfaces[index],)*2, limits["temperature_K"], "one-sided contact temperatures")
    _compare(cell_source, [0.0]*n, limits["cell_balance_W"], "zero volumetric source")
    _compare(region_source, [0.0]*3, limits["material_balance_W"], "material sources")
    balance = [power[i]-power[i+1]+cell_source[i] for i in range(n)]
    cell_error = _compare(balance, [0.0]*n, limits["cell_balance_W"], "cell power balance")
    for j in range(3):
        start, end = 2*j, 2*j+2
        require(abs(sum(cell_source[start:end])-region_source[j]) <= limits["material_balance_W"] and
                abs(power[start]-power[end]+region_source[j]) <= limits["material_balance_W"], "material power balance")
    require(abs(sum(outward)-sum(region_source)) <= limits["total_balance_W"], "total power balance")
    return {"status": "PASS", "operation": "layered_steady", "max_temperature_error_K": temperature_error,
            "max_face_power_error_W": power_error, "max_cell_imbalance_W": cell_error,
            "signed_power_W": power[0], "thermal_resistance_K_W": result["thermal_resistance_K_W"]}


TRANSIENT_SHA = "dafb8abfc4933b43fb1056ed79893223d57089149c5e25b6aeceec77435256bb"
TRANSIENT_REFERENCE = "522227934aaaebef267b9024853983a25d754e6bf5ddd2e2652b37b90e1ab9b5"
TRANSIENT_FIELDS = COMMON | {"times", "dt_s", "completed_steps", "interval_mean_temperature",
                             "interval_source_heat", "cumulative_face_heat", "material_energy", "cumulative_source_heat"}


@lru_cache(maxsize=1)
def _transient_inputs():
    fixture = checked_json(TRIALS/"layered_transient_v1.json", 17848, TRANSIENT_SHA)
    refs = checked_json(TRIALS/"layered_transient_reference_v1.json", 74766, TRANSIENT_REFERENCE)
    require(refs["schema"] == "ASC-LAYERED-TRANSIENT-REFERENCE-1" and
            refs["cases"].keys() == fixture["operations"].keys(), "registered reference selectors")
    return fixture, refs["cases"]


def _matrix(result, key, unit, axis, rows, columns):
    values = _values(result, key, unit, ["time", axis], [rows, columns])
    return [values[i:i+columns] for i in range(0, len(values), columns)]


def _observe(result, ref, desc, limits):
    """Compare every original SI field, including independent fully and semi-discrete references."""
    n = len(ref["centers_m"])
    per_region = ref["n_per_region"]
    faces = _values(result, "faces", "m", ["x"], [n+1])
    centers = _values(result, "centers", "m", ["x"], [n])
    _compare(faces, desc["geometry"]["faces_m"], limits["coordinate_m"], "ordered faces")
    _compare(centers, ref["centers_m"], limits["coordinate_m"], "cell centers")
    region = result["cell_region"]
    require(type(region) is list and region == [i//per_region for i in range(n)] and
            all(type(j) is int for j in region), "transient material identity")
    times = _values(result, "times", "s", ["time"], [3])
    require(times == desc["schedule"]["observations_s"] and type(result["completed_steps"]) is int and
            result["completed_steps"] == desc["schedule"]["steps"] == ref["steps"] and
            type(result["dt_s"]) is float and result["dt_s"] == ref["dt_s"], "time schedule")
    temperature = _matrix(result, "temperature", "K", "x", 3, n)
    power = _matrix(result, "face_power", "W", "x", 3, n+1)
    trace = _matrix(result, "interface_temperature", "K", "component", 3, 2)
    stored = _matrix(result, "material_energy", "J", "component", 3, 3)
    area = desc["geometry"]["area_m2"]
    full, spatial, temporal, max_power = [], [], [], []
    for t, sample in enumerate(ref["observations"]):
        field, flux = temperature[t], power[t]
        full.append(_compare(field, sample["full_K"], limits["fully_discrete_K"], "fully discrete temperature"))
        spatial.append(max(abs(x-y) for x,y in zip(field, sample["continuum_K"], strict=True)))
        temporal.append(max(abs(x-y) for x,y in zip(field, sample["semi_K"], strict=True)))
        max_power.append(_compare(flux, sample["all_face_power_W"], limits["power_W"], "signed boundary/contact/face power"))
        ext = [desc["boundaries"]["left"]["temperature_K"], *field, desc["boundaries"]["right"]["temperature_K"]]
        from_field = [g*(ext[i]-ext[i+1]) for i,g in enumerate(ref["conductances_W_K"])]
        _compare(flux, from_field, limits["power_W"], "face powers reconstructed from temperatures")
        for j in range(3):
            lo, hi = per_region*j, per_region*(j+1)
            energy = math.fsum(ref["mass_capacity_J_K"][i]*(field[i]-293.15) for i in range(lo,hi))
            _compare([stored[t][j]], [energy], limits["heat_J"], "material enthalpy")
            if j < 2:
                left = field[hi-1] - flux[hi]*(faces[hi]-centers[hi-1])/(area*desc["regions"][j]["k_W_m_K"])
                right = field[hi] + flux[hi]*(centers[hi]-faces[hi])/(area*desc["regions"][j+1]["k_W_m_K"])
                _compare([left,right], [trace[t][j]]*2, limits["trace_K"], "two one-sided contact traces")
    require(spatial[0] <= limits["initial_K"], "analytic initial temperatures")
    return temperature, stored, times, {"fully_discrete_K":max(full), "continuum_K":max(spatial),
                                         "semidiscrete_K":max(temporal), "max_face_power_error_W":max(max_power)}


def _integrals(result, ref, descriptor, limits, temperature, stored, times):
    """Reconstruct interval face heat and local, layer and domain energy balance."""
    n = len(ref["centers_m"])
    per_region = ref["n_per_region"]
    means = _matrix(result, "interval_mean_temperature", "K", "x", 2, n)
    source = _matrix(result, "interval_source_heat", "J", "x", 2, n)
    cumulative = _matrix(result, "cumulative_face_heat", "J", "x", 3, n+1)
    layer_source = _matrix(result, "cumulative_source_heat", "J", "component", 3, 3)
    require(all(x == 0 for x in cumulative[0] + layer_source[0]), "initial integrated heat")
    local = material = domain = 0.
    for t, iv in enumerate(ref["intervals"]):
        duration = times[t+1] - times[t]
        face_heat = [b-a for a,b in zip(cumulative[t], cumulative[t+1], strict=True)]
        _compare(means[t], iv["mean_temperature_K"], limits["interval_mean_K"], "CN mean temperature")
        _compare(source[t], iv["source_heat_J"], limits["heat_J"], "integrated manufactured forcing")
        _compare(face_heat, iv["face_heat_J"], limits["heat_J"], "signed cumulative transfers")
        mean_ext = [descriptor["boundaries"]["left"]["temperature_K"], *means[t], descriptor["boundaries"]["right"]["temperature_K"]]
        derived = [duration*g*(mean_ext[i]-mean_ext[i+1]) for i,g in enumerate(ref["conductances_W_K"])]
        _compare(face_heat, derived, limits["heat_J"], "integrated face constitutive law")
        for i, mass in enumerate(ref["mass_capacity_J_K"]):
            delta = mass*(temperature[t+1][i]-temperature[t][i])
            local = max(local,abs(delta-source[t][i]-face_heat[i]+face_heat[i+1]))
        for j in range(3):
            lo, hi = per_region*j, per_region*(j+1)
            deposited = layer_source[t+1][j] - layer_source[t][j]
            _compare([deposited], [math.fsum(source[t][lo:hi])], limits["heat_J"], "material source integral")
            delta = stored[t+1][j] - stored[t][j]
            material = max(material,abs(delta-deposited-face_heat[lo]+face_heat[hi]))
        residual = (math.fsum(stored[t+1])-math.fsum(stored[t])-math.fsum(source[t])-face_heat[0]+face_heat[-1])
        domain = max(domain,abs(residual))
    require(local <= limits["cell_balance_J"] and material <= limits["material_balance_J"] and
            domain <= limits["total_balance_J"], "transient energy closure")
    return {"cell_balance_J":local, "material_balance_J":material, "domain_balance_J":domain}


def verify(result, operation=None):
    """Verify one fixed selector against the corresponding registered physical and SI contracts."""
    require(type(result) is dict, "thermal result must be an object")
    op = result.get("operation") if operation is None else operation
    if op == "layered_steady":
        return _steady(result)
    fixture, refs = _transient_inputs()
    require(type(op) is str and op in refs, "unknown registered thermal selector")
    fields(result, TRANSIENT_FIELDS)
    descriptor, ref, limits = fixture["operations"][op], refs[op], fixture["limits"]
    _metadata(result, op, fixture, TRANSIENT_SHA, descriptor)
    temp, stored, times, errors = _observe(result, ref, descriptor, limits)
    balance = _integrals(result, ref, descriptor, limits, temp, stored, times)
    return {"status":"PASS","operation":op,"sampled_temperatures":sum(map(len,temp)),**errors,**balance}


def verify_study(results):
    """Check the full family, control comparisons and independent spatial and temporal orders."""
    fixture, refs = _transient_inputs()
    require(type(results) is dict and results.keys() == set(refs) | {"layered_steady"}, "complete thermal family")
    cases = {op:verify(result, op) for op,result in results.items()}
    orders = {}
    limits = fixture["limits"]
    for group, error, bound in (("space","continuum_K","space_max_continuum_K"),
                                ("time","semidiscrete_K","time_max_semidiscrete_K")):
        family = [cases[f"layered_{group}_{i}"] for i in (1,2,3)]
        errors = [row[error] for row in family]
        require(all(0 < a <= b for a,b in zip(errors,limits[bound],strict=True)), "refinement error bound")
        if group == "space":
            require(all(r["semidiscrete_K"] <= limits["space_time_error_fraction"]*r["continuum_K"]
                        for r in family), "space-study temporal error")
        orders[group] = [math.log2(x/y) for x,y in zip(errors,errors[1:])]
        low, high = limits[group+"_order"]
        require(all(low <= order <= high for order in orders[group]), "refinement order")
    return {"status":"PASS", "cases":cases, "orders":orders, "empirical_validation":"NOT_RUN"}


def check_cancel_sample(observation):
    """Inspect the actual first completed coarse step, independently of the worker's solver."""
    fixture, refs = _transient_inputs()
    control, limits = fixture["cancel"], fixture["limits"]
    op = control["operation"]
    expected = {"schema":control["schema"], "operation":op, "fixture_sha256":TRANSIENT_SHA,
                "descriptor_sha256":binding(fixture["operations"][op]),
                "completed_steps":control["completed_steps"], "time_s":control["time_s"]}
    fields(observation, set(expected) | {"temperature","face_power"})
    require(canonical({k:observation[k] for k in expected}) == canonical(expected), "cancellation binding")
    ref = refs[op]["first_step"]
    _compare(_values(observation,"temperature","K",["x"],[6]),ref["full_K"],limits["fully_discrete_K"],
             "cancellation first-step temperature")
    _compare(_values(observation,"face_power","W",["x"],[7]),ref["all_face_power_W"],limits["power_W"],
             "cancellation first-step powers")
