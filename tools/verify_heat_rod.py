"""Replay the six fixed heat histories and their heat budgets using independent scalar arithmetic."""

import argparse
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asc.numerical_arrays import binding, unpack_quantity
from tools.numerical_cycle import read

FIXTURE_PATH = ROOT / "trials/heat_rod_v1.json"
REGISTERED_SHA256 = "9366c6c37a31f9f9e4ac91c5f3ec726fc8983381271fefc546f78b2705870013"
PI = Decimal("3.141592653589793238462643383279502884197169399375105820974944592307816406286")
D = Decimal


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sin_pi_fraction(numerator, denominator):
    """Evaluate sin(pi*p/q) for a grid fraction in [0,1], using reflection and a Taylor sum."""
    x = PI * min(numerator, denominator - numerator) / denominator
    term = total = x
    for j in range(1, 43):
        term *= -x * x / ((2*j) * (2*j + 1))
        total += term
    return total


def quantity(record, name, shape, axes, unit):
    """Decode one dimensioned array with the required field shape and axis ordering."""
    actual, values = unpack_quantity(record[name], axes, unit)
    require(actual == shape, name + " shape")
    return values


def check_case(case, rod, n, steps):
    """Check every node and time against continuum, semi-discrete and fully discrete references."""
    require(type(case) is dict and set(case) == {
        "interior_nodes", "completed_steps", "dt_s", "coordinates", "times",
        "temperature_difference", "cumulative_left_out", "cumulative_right_out"}, "heat case fields")
    require(type(case["interior_nodes"]) is int and case["interior_nodes"] == n and
            type(case["completed_steps"]) is int and case["completed_steps"] == steps, "mesh or step count")
    times = rod["observation_times_s"]
    count, width = len(times), n + 2
    dt = D(str(times[-1])) / steps
    require(type(case["dt_s"]) is float and D.from_float(case["dt_s"]) == dt, "time step")
    require(quantity(case, "times", [count], ["time"], "s") == times, "observation times")
    length = D(str(rod["geometry"]["length_m"]))
    area = D(str(rod["geometry"]["cross_section_m2"]))
    h = length / (n + 1)
    coordinates = quantity(case, "coordinates", [width], ["space"], "m")
    require(all(D.from_float(x) == j*h for j, x in enumerate(coordinates)), "node coordinates")
    field = quantity(case, "temperature_difference", [count, width], ["time", "space"], "K")
    left = quantity(case, "cumulative_left_out", [count], ["time"], "J")
    right = quantity(case, "cumulative_right_out", [count], ["time"], "J")
    require(left[0] == right[0] == 0.0, "initial end heat")

    material = rod["material"]
    capacity = D(str(material["density_kg_m3"])) * D(str(material["specific_heat_J_kg_K"]))
    k = D(str(material["conductivity_W_m_K"]))
    alpha = k / capacity
    continuum_rate = alpha * (PI/length)**2
    mesh_rate = 4 * alpha * (sin_pi_fraction(1, 2*(n + 1))/h)**2
    half = mesh_rate * dt / 2
    multiplier = (1 - half) / (1 + half)
    amplitude = D(str(rod["initial_mode"]["amplitude_K"]))
    initial = [amplitude * sin_pi_fraction(j, n + 1) for j in range(width)]
    initial_end_power = k * area * initial[1] / h
    limits = rod["limits"]
    max_continuum = max_time = max_discrete = max_balance = max_end_heat = D(0)
    last_field = None
    previous_energy = previous_out = D(0)
    for index, t in enumerate(times):
        time = D(str(t))
        step = int(time / dt)
        require(step * dt == time, "time does not index a computed step")
        factors = ((-continuum_rate*time).exp(), (-mesh_rate*time).exp(), multiplier**step)
        row = [D.from_float(x) for x in field[index*width:(index+1)*width]]
        require(row[0] == row[-1] == 0, "Dirichlet boundaries")
        require(all(x > 0 for x in row[1:-1]), "positive temperature difference")
        if last_field is not None:
            require(all(x < y for x, y in zip(row[1:-1], last_field[1:-1], strict=True)), "monotone decay")
        errors = [max(abs(x - x0*f) for x, x0 in zip(row, initial, strict=True)) for f in factors]
        if index == 0:
            require(errors[0] <= D(str(limits["initial_error_K"])), "initial sine")
        max_continuum = max(max_continuum, errors[0])
        max_time = max(max_time, errors[1])
        max_discrete = max(max_discrete, errors[2])
        # This independent geometric sum integrates one face. It does not derive either
        # reported end heat from the computed field's loss of stored energy.
        expected_end = initial_end_power * dt * (1 + multiplier) / 2 * (1 - factors[2]) / (1 - multiplier)
        left_out, right_out = D.from_float(left[index]), D.from_float(right[index])
        max_end_heat = max(max_end_heat, abs(left_out - expected_end), abs(right_out - expected_end))
        energy = capacity * area * h * sum(row)
        out = left_out + right_out
        if index:
            require(left[index] > left[index-1] and right[index] > right[index-1], "outgoing heat direction")
            max_balance = max(max_balance, abs(energy - previous_energy + out - previous_out))
        previous_energy, previous_out, last_field = energy, out, row

    require(max_discrete < D(str(limits["fully_discrete_error_K"])), "fully discrete temperature")
    require(max_end_heat < D(str(limits["end_heat_error_J"])), "end heat against Fourier flux")
    require(max_balance < D(str(limits["energy_balance_J"])), "interval heat balance")
    return {"interior_nodes": n, "steps": steps, "field_values": count*width,
            "max_continuum_K": float(max_continuum), "max_semidiscrete_K": float(max_time),
            "max_fully_discrete_K": float(max_discrete), "max_balance_J": float(max_balance),
            "max_end_heat_error_J": float(max_end_heat)}


def verify(result):
    """Require the registered physical problem, six distinct cases, refinement and interrupted-run evidence."""
    raw = FIXTURE_PATH.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REGISTERED_SHA256, "registered fixture source")
    rod = json.loads(raw)
    require(type(result) is dict and set(result) == {"schema", "status", "fixture", "fixture_sha256", "cases",
            "interrupted", "empirical_validation"} and result["schema"] == "ASC-S1-HEAT-RESULT-1" and
            result["fixture_sha256"] == REGISTERED_SHA256 and binding(result["fixture"]) == binding(rod) and
            result["status"] == "PASS" and result["empirical_validation"] == "NOT_RUN", "fixed rod or disposition")
    require(binding(result["interrupted"]) == binding({"status": "STEP_BUDGET_EXCEEDED",
            "completed_steps": rod["failure_control"]["permitted_steps"], "accepted_field": None}), "failure control")
    space, time = rod["space_study"], rod["time_study"]
    schedule = [(n, space["time_steps"]) for n in space["interior_nodes"]]
    schedule += [(time["interior_nodes"], s) for s in time["time_steps"]]
    require(type(result["cases"]) is list and len(result["cases"]) == len(schedule), "six registered histories")
    with localcontext() as ctx:
        ctx.prec = 70
        rows = [check_case(case, rod, n, steps) for case, (n, steps) in zip(result["cases"], schedule, strict=True)]
    split = len(space["interior_nodes"])
    spatial, temporal = rows[:split], rows[split:]
    limits = rod["limits"]
    for row in spatial:
        require(row["max_semidiscrete_K"] < limits["space_study_time_error_fraction"] * row["max_continuum_K"],
                "time error contaminates space study")
    orders = {}
    for label, study, key, bounds in (("space", spatial, "max_continuum_K", space["continuum_error_limits_K"]),
                                      ("time", temporal, "max_semidiscrete_K", time["semidiscrete_error_limits_K"])):
        errors = [row[key] for row in study]
        require(all(0 < e < b for e, b in zip(errors, bounds, strict=True)), label + " absolute errors")
        orders[label] = [math.log2(a/b) for a, b in zip(errors, errors[1:])]
        lo, hi = limits["order_interval"]
        require(all(lo <= order <= hi for order in orders[label]), label + " convergence order")
    return {"status": "PASS", "fixture_sha256": REGISTERED_SHA256, "cases": rows, "orders": orders,
            "field_values": sum(row["field_values"] for row in rows), "empirical_validation": "NOT_RUN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.path.stat().st_size > 65536:
            raise ValueError("heat result size")
        print(json.dumps(verify(read(args.path)), sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError) as exc:
        parser.exit(1, str(exc) + "\n")
