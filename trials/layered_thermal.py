"""Finite, source-bound three-layer thermal rod selectors."""
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.registered_results import checked_json
from asc.thermal_control_volume import LayeredRod, crank_nicolson
from asc.thermal_problem import validate_problem

FIXTURE = Path(__file__).with_name("layered_thermal_v1.json")
REGISTERED = "4b1274f91878c6284d46b3cf626b17721c4d8157ded115fe1f11557764671b21"


TRANSIENT = FIXTURE.with_name("layered_transient_v1.json")
TRANSIENT_HASH = "dafb8abfc4933b43fb1056ed79893223d57089149c5e25b6aeceec77435256bb"


def _case(operation):
    if type(operation) is not str:
        raise ValueError("unknown layered thermal selector")
    if operation == "layered_steady":
        spec = checked_json(FIXTURE, 2077, REGISTERED)
        descriptor = spec["descriptor"]
        registered = REGISTERED
    else:
        spec = checked_json(TRANSIENT, 17848, TRANSIENT_HASH)
        if operation not in spec["operations"]:
            raise ValueError("unknown layered thermal selector")
        descriptor = spec["operations"][operation]
        registered = TRANSIENT_HASH
    return spec, descriptor, registered, validate_problem(descriptor)


def validate_case(operation):
    """Refuse unknown or modified selector inputs before native process launch."""
    _case(operation)


def _quantity(values, axis, unit):
    return quantity_array([len(values)], [axis], list(values), unit)


def _steady(rod):
    """Compute temperatures and face powers via a sparse linear solve; use the independent analytic check later."""
    import numpy as np
    from scipy.sparse.linalg import splu

    source = np.zeros_like(rod.capacity)
    excess = splu(rod.operator.tocsc()).solve(rod.lift_W + source)
    power = rod.powers(excess)
    field = _quantity((rod.left_K + excess).tolist(), "x", "K")
    return {
        "faces": _quantity(rod.faces.tolist(), "x", "m"),
        "centers": _quantity(rod.centers.tolist(), "x", "m"),
        "cell_region": rod.region.tolist(),
        "temperature": field, "temperature_sha256": binding(field),
        "face_power": _quantity(power.tolist(), "x", "W"),
        "interface_temperature": _quantity(rod.contacts(excess, power), "component", "K"),
        "boundary_power_out": _quantity([-float(power[0]),float(power[-1])], "component", "W"),
        "cell_source": _quantity(source.tolist(), "x", "W"),
        "material_source": _quantity(np.bincount(rod.region, weights=source).tolist(), "component", "W"),
        "thermal_resistance_K_W": float(np.sum(1 / rod.g)),
    }


def _transient(rod, descriptor, reference_K, first_step=None):
    """Integrate the distributed source and every oriented face through each accepted CN step."""
    import numpy as np

    t = descriptor["schedule"]
    times, steps = t["observations_s"], t["steps"]
    dt = times[-1] / steps
    sample_steps = {round(time/dt) for time in times}
    physics = descriptor["physics"]
    area = descriptor["geometry"]["area_m2"]
    cumulative_r = np.cumsum(2 * rod.half_resistance)
    total_r = cumulative_r[-1]
    s = (cumulative_r - rod.half_resistance) / total_r
    lift = (rod.right_K - rod.left_K) * s
    amplitude = physics["amplitude_K"] * np.sin(np.pi * s)
    gamma = physics["decay_rate_per_s"]
    # Q*volume uses k, volumetric capacity and width separately on every material.
    source0 = amplitude * (rod.volume * np.pi**2 / (rod.k * (total_r * area)**2) - gamma * rod.capacity)
    u = lift + amplitude
    advance = crank_nicolson(rod.capacity, rod.operator, dt)
    power = rod.powers(u)
    previous_source = source0
    cumulative_heat = np.zeros_like(power)
    interval_integral = np.zeros_like(u)
    deposited = np.zeros_like(u)
    source_total = np.zeros(len(descriptor["regions"]))
    fields, face_powers, face_heats, contacts = [], [], [], []
    inventories, source_totals, means, deposits = [], [], [], []
    last_time = 0.
    for step in range(steps + 1):
        time = step * dt
        if step:
            source = np.exp(-gamma * time) * source0
            added = dt/2 * (previous_source + source)
            new = advance(u, dt * rod.lift_W + added)
            new_power = rod.powers(new)
            cumulative_heat += dt/2 * (power + new_power)
            interval_integral += dt/2 * (u + new)
            deposited += added
            u, power, previous_source = new, new_power, source
            if step == 1 and first_step is not None:
                first_step(time, rod.left_K + u, power)
        if step in sample_steps:
            fields.extend((rod.left_K + u).tolist())
            face_powers.extend(power.tolist())
            face_heats.extend(cumulative_heat.tolist())
            contacts.extend(rod.contacts(u, power))
            inventories.extend(np.bincount(rod.region, weights=rod.capacity * (u + (rod.left_K-reference_K))).tolist())
            source_total += np.bincount(rod.region, weights=deposited)
            source_totals.extend(source_total.tolist())
            if step:
                means.extend((rod.left_K + interval_integral/(time-last_time)).tolist())
                deposits.extend(deposited.tolist())
            interval_integral.fill(0.)
            deposited.fill(0.)
            last_time = time
    count, n, materials = len(times), len(rod.centers), len(descriptor["regions"])

    def history(values, samples, width, axis, units):
        return quantity_array([samples, width], ["time", axis], values, units)

    field = history(fields,count,n,"x","K")
    return {
        "faces": _quantity(rod.faces.tolist(), "x", "m"),
        "centers": _quantity(rod.centers.tolist(), "x", "m"), "cell_region": rod.region.tolist(),
        "times": _quantity(times,"time","s"), "completed_steps": steps, "dt_s": dt,
        "temperature": field, "temperature_sha256": binding(field),
        "interval_mean_temperature": history(means,count-1,n,"x","K"),
        "interval_source_heat": history(deposits,count-1,n,"x","J"),
        "face_power": history(face_powers,count,n+1,"x","W"),
        "cumulative_face_heat": history(face_heats,count,n+1,"x","J"),
        "interface_temperature": history(contacts,count,materials-1,"component","K"),
        "material_energy": history(inventories,count,materials,"component","J"),
        "cumulative_source_heat": history(source_totals,count,materials,"component","J"),
    }


def cancel_probe(acknowledge):
    """Return the full completed first step to the supervising cancellation protocol."""
    op = "layered_space_1"
    spec, descriptor, registered, desc_hash = _case(op)

    def after_step(time, absolute_temperature, powers):
        acknowledge({"schema": spec["cancel"]["schema"], "operation": op, "fixture_sha256": registered,
                     "descriptor_sha256": desc_hash, "completed_steps": 1, "time_s": time,
                     "temperature": _quantity(absolute_temperature.tolist(), "x", "K"),
                     "face_power": _quantity(powers.tolist(), "x", "W")})
        raise RuntimeError("cancellation callback returned to thermal solver")

    _transient(LayeredRod(descriptor), descriptor, spec["energy_reference_K"], after_step)
    raise RuntimeError("thermal cancellation observation missed")


def run(operation):
    """Run a source-bound steady or transient selector, validating every SI observable before returning."""
    from tools.verify_layered_thermal import verify

    spec, descriptor, registered, desc_hash = _case(operation)
    rod = LayeredRod(descriptor)
    if descriptor["physics"]["mode"] == "STEADY":
        values = _steady(rod)
    else:
        values = _transient(rod, descriptor, spec["energy_reference_K"])
    result = {
        "schema": spec["result_schema"], "operation": operation, "status": "PASS", "scope": spec["scope"],
        "empirical_validation": spec["empirical_validation"], "fixture_sha256": registered,
        "descriptor_sha256": desc_hash, **values,
    }
    verify(result, operation)
    return result
