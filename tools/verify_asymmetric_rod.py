"""Replay signed heat, energy and temperature against three independent modal references."""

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

FIXTURE = ROOT / "trials/asymmetric_rod_v1.json"
REGISTERED = "63e8ea6345fba30e1316857f6c75044de0d54f1cc05a084428f43897bacd4829"


def _registered():
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REGISTERED, "asymmetric registration")
    return json.loads(raw)


def _spectra(rod, n, dt):
    """Evaluate analytic sine shapes, both Laplacian spectra and CN factors using scalar math."""
    k = rod["material"]["conductivity_W_m_K"]
    rho_c = rod["material"]["density_kg_m3"] * rod["material"]["specific_heat_J_kg_K"]
    length, area = rod["geometry"]["length_m"], rod["geometry"]["cross_section_m2"]
    h = length / (n + 1)
    modes = []
    for term in rod["initial_modes"]:
        mode, amplitude = term["mode"], term["amplitude_K"]
        theta = mode * math.pi / (n + 1)
        continuous = k/rho_c * (mode * math.pi / length)**2
        discrete = k/rho_c * (2 * math.sin(theta/2) / h)**2
        half = dt * discrete / 2
        g = (1 - half) / (1 + half)
        shape = [0.0, *(amplitude * math.sin(theta*j) for j in range(1, n+1)), 0.0]
        # The right adjacent value of mode m is (-1)^(m+1) times its left value.
        orientation = 1 if mode % 2 else -1
        continuum_flux = k * area * amplitude * mode * math.pi / length
        discrete_flux = k * area * shape[1] / h
        modes.append((shape, continuous, discrete, g, orientation, continuum_flux, discrete_flux))
    return modes


def check_cancel_sample(observation):
    """Independently check the acknowledged first step of the registered cancellation case."""
    rod = _registered()
    n = rod["space_study"]["interior_nodes"][0]
    dt = rod["observation_times_s"][-1] / rod["space_study"]["time_steps"]
    modes = _spectra(rod, n, dt)
    boundary = rod["boundaries_K"]
    expected = boundary["left"] + (boundary["right"] - boundary["left"]) / (n + 1)
    expected += sum(shape[1] * g for shape, _, _, g, *_ in modes)
    require(type(observation) is list and len(observation) == 2 and type(observation[0]) is int
            and observation[0] == 1 and type(observation[1]) is float
            and abs(observation[1] - expected) < rod["limits"]["fully_discrete_K"], "cancelled rod first step")


def _case(case, rod, n, steps):
    fields = {"interior_nodes", "completed_steps", "dt_s", "coordinates", "times", "temperature", "stored_energy",
              "left_out_W", "right_out_W", "left_out_J", "right_out_J"}
    require(type(case) is dict and set(case) == fields, "asymmetric case keys")
    require(type(case["interior_nodes"]) is int and case["interior_nodes"] == n
            and type(case["completed_steps"]) is int and case["completed_steps"] == steps, "resolution")
    times = rod["observation_times_s"]
    dt = times[-1] / steps
    require(type(case["dt_s"]) is float and case["dt_s"] == dt, "time step")
    count, width = len(times), n + 2

    def series(name, unit):
        return quantity(case, name, [count], ["time"], unit)

    require(series("times", "s") == times, "observation times")
    length, area = rod["geometry"]["length_m"], rod["geometry"]["cross_section_m2"]
    material = rod["material"]
    capacity = area * material["density_kg_m3"] * material["specific_heat_J_kg_K"]
    left, right = rod["boundaries_K"]["left"], rod["boundaries_K"]["right"]
    h = length / (n + 1)
    require(quantity(case, "coordinates", [width], ["space"], "m") == [j*h for j in range(width)], "coordinates")
    temperature = quantity(case, "temperature", [count, width], ["time", "space"], "K")
    energy = series("stored_energy", "J")
    powers = [series(face + "_out_W", "W") for face in ("left", "right")]
    heats = [series(face + "_out_J", "J") for face in ("left", "right")]
    require(all(heat[0] == 0 for heat in heats), "initial face heat")
    steady = [left + (right - left)*j/(n + 1) for j in range(width)]
    steady_power = material["conductivity_W_m_K"] * area * (right - left) / length
    modes = _spectra(rod, n, dt)
    maxima = [0.0, 0.0, 0.0]
    max_power = max_heat = max_balance = max_cont_power = max_cont_heat = 0.0
    continuum_watts = []
    limits = rod["limits"]
    for index, time in enumerate(times):
        step = int(time / dt)
        require(step * dt == time, "observation step")
        row = temperature[index*width:(index+1)*width]
        require((row[0], row[-1]) == (left, right), "Dirichlet boundary identity")
        factors = [(math.exp(-lc*time), math.exp(-lh*time), g**step) for _, lc, lh, g, *_ in modes]
        for reference in range(3):
            error = max(abs(row[j] - (steady[j] + sum(m[0][j] * f[reference] for m, f in zip(modes, factors))))
                        for j in range(width))
            if index == 0:
                require(error < limits["initial_K"], "initial modal field or lifting")
            maxima[reference] = max(maxima[reference], error)

        observed_energy = capacity * h * (math.fsum(value - left for value in row[1:-1]) + (right - left)/2)
        require(abs(energy[index] - observed_energy) < limits["energy_J"], "stored energy from field")
        if index:
            balance = energy[index] - energy[index-1] + sum(q[index] - q[index-1] for q in heats)
            max_balance = max(max_balance, abs(balance))
        continuum_watts.append([])
        for face in (0, 1):
            base = steady_power if face == 0 else -steady_power
            p_discrete = p_continuum = base
            q_discrete = q_continuum = base*time
            for (_, lc, _, g, parity, pc, pd), (fc, _, fd) in zip(modes, factors):
                sign = 1 if face == 0 else parity
                p_continuum += sign * pc * fc
                q_continuum += sign * pc * (-math.expm1(-lc*time)) / lc
                p_discrete += sign * pd * fd
                # Sum trapezoids at every internal step without reconstructing the solver's step loop.
                q_discrete += sign * pd * dt/2 * (1+g) * (1-fd) / (1-g)
            continuum_watts[index].append(p_continuum)
            max_power = max(max_power, abs(powers[face][index] - p_discrete))
            max_heat = max(max_heat, abs(heats[face][index] - q_discrete))
            max_cont_power = max(max_cont_power, abs(powers[face][index] - p_continuum))
            max_cont_heat = max(max_cont_heat, abs(heats[face][index] - q_continuum))

    require(maxima[2] < limits["fully_discrete_K"], "fully discrete temperature or lifting")
    require(max_power < limits["power_W"], "signed face power")
    require(max_heat < limits["face_heat_J"], "individual face heat integral")
    require(max_balance < limits["energy_J"], "interval conservation")
    require(continuum_watts[0][1] > 0 > continuum_watts[-1][1]
            and powers[1][0] > 0 > powers[1][-1], "right boundary direction reversal")
    return {"interior_nodes": n, "steps": steps, "field_values": len(temperature), "continuum_K": maxima[0],
            "semidiscrete_K": maxima[1], "fully_discrete_K": maxima[2], "power_error_W": max_power,
            "heat_error_J": max_heat, "imbalance_J": max_balance, "continuum_power_error_W": max_cont_power,
            "continuum_heat_error_J": max_cont_heat, "initial_continuum_left_right_W": continuum_watts[0],
            "final_continuum_left_right_W": continuum_watts[-1],
            "final_computed_left_right_W": [trace[-1] for trace in powers]}


def verify(result):
    """Consume every emitted value in the registered six-case result and check both refinements."""
    rod = _registered()
    require(type(result) is dict and set(result) == {"schema", "status", "fixture", "fixture_sha256", "cases",
            "empirical_validation", "interrupted"} and result["schema"] == "ASC-S2-ASYMMETRIC-ROD-RESULT-1"
            and result["status"] == "PASS" and result["fixture_sha256"] == REGISTERED
            and binding(result["fixture"]) == binding(rod) and result["empirical_validation"] == "NOT_RUN",
            "asymmetric problem binding")
    require(binding(result["interrupted"]) == binding({"status": "STEP_BUDGET_EXCEEDED",
            "completed_steps": rod["controls"]["stop_after_steps"], "accepted_field": None}), "step budget")
    space, time, limits = rod["space_study"], rod["time_study"], rod["limits"]
    schedule = [(n, space["time_steps"]) for n in space["interior_nodes"]]
    schedule.extend((time["interior_nodes"], steps) for steps in time["time_steps"])
    require(type(result["cases"]) is list and len(result["cases"]) == len(schedule), "case coverage")
    rows = [_case(case, rod, n, steps) for case, (n, steps) in zip(result["cases"], schedule, strict=True)]
    split = len(space["interior_nodes"])
    for row in rows[:split]:
        require(row["semidiscrete_K"] < limits["space_time_error_fraction"] * row["continuum_K"],
                "temporal contamination")
    finest = rows[split-1]
    require(finest["continuum_power_error_W"] < limits["finest_continuum_power_W"]
            and finest["continuum_heat_error_J"] < limits["finest_continuum_face_heat_J"], "continuum face traces")
    orders = {}
    for name, group, metric, bounds in (
            ("space", rows[:split], "continuum_K", space["continuum_error_limits_K"]),
            ("time", rows[split:], "semidiscrete_K", time["semidiscrete_error_limits_K"])):
        errors = [row[metric] for row in group]
        require(all(0 < e < bound for e, bound in zip(errors, bounds, strict=True)), name + " field error")
        orders[name] = [math.log2(a/b) for a, b in zip(errors, errors[1:])]
        lo, hi = limits["order_interval"]
        require(all(lo <= order <= hi for order in orders[name]), name + " refinement")
    return {"status": "PASS", "cases": rows, "orders": orders,
            "field_values": sum(row["field_values"] for row in rows), "empirical_validation": "NOT_RUN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        require(args.path.stat().st_size <= 65536, "asymmetric result size")
        print(json.dumps(verify(read(args.path)), sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError) as exc:
        parser.exit(1, str(exc) + "\n")
