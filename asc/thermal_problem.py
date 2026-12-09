"""Validate the versioned internal thermal-control-volume descriptor without native imports."""
import math
import re

from asc.numerical_arrays import binding


class InvalidThermalProblem(ValueError):
    """An inconsistent, malformed or out-of-budget descriptor."""


class UnsupportedThermalProblem(ValueError):
    """A well-formed request for an unimplemented dimension, physics or convention."""


def _check(condition, label):
    if not condition:
        raise InvalidThermalProblem(label)


def _keys(obj, *keys):
    _check(type(obj) is dict and obj.keys() == set(keys), "thermal object fields")


def _number(value, label, *, positive=False):
    _check(type(value) is float and math.isfinite(value) and (not positive or value > 0), label)


def _count(value, maximum, label):
    _check(type(value) is int and 1 <= value <= maximum, label)


def _word(value, supported, label):
    _check(type(value) is str and 0 < len(value) <= 80, label)
    if value not in supported:
        raise UnsupportedThermalProblem(label)


def validate_problem(problem):
    """Return a canonical digest for a versioned internal thermal descriptor.

    Rectangular ASC-THERMAL-PROBLEM-{1,2,3} descriptors retain their original
    schema-specific SI, geometry, observation, capacity and byte-budget contracts.
    The layered rod supplies explicit nonuniform faces and the declared SI units.
    This function validates a description. Native execution uses fixed selectors.
    """
    _check(type(problem) is dict and type(problem.get("schema")) is str, "thermal descriptor version")
    if problem["schema"] in ("ASC-THERMAL-PROBLEM-1", "ASC-THERMAL-PROBLEM-2", "ASC-THERMAL-PROBLEM-3"):
        from asc.thermal_descriptor import validate
        try:
            return validate(problem)
        except (ValueError, TypeError, OverflowError) as exc:
            raise InvalidThermalProblem(str(exc)) from exc
    _word(problem["schema"], ("ASC-THERMAL-CONTROL-VOLUME-1",), "thermal descriptor version")
    d = problem
    _keys(d, "schema", "dimensions", "axes", "grid_location", "units", "geometry", "regions",
          "boundaries", "physics", "schedule", "budgets")
    _count(d["dimensions"], 3, "coordinate dimension")
    axes = d["axes"]
    _check(type(axes) is list and len(axes) == d["dimensions"] and all(type(a) is str for a in axes)
           and len(set(axes)) == len(axes), "ordered coordinate axes")
    if d["dimensions"] != 1 or axes != ["x"]:
        raise UnsupportedThermalProblem("axis geometry")
    _word(d["grid_location"], ("CELL_CENTERS",), "grid location")
    units = {"coordinates": "m", "area": "m2", "conductivity": "W/(m K)", "capacity": "J/(m3 K)",
             "temperature": "K", "time": "s", "volumetric_source": "W/m3"}
    _keys(d["units"], *units)
    _check(d["units"] == units, "inconsistent SI units")
    limits = d["budgets"]
    _keys(limits, "max_cells", "max_steps", "max_result_bytes")
    _count(limits["max_cells"], 24, "cell budget")
    _count(limits["max_steps"], 512, "time step budget")
    _count(limits["max_result_bytes"], 62000, "result byte budget")
    geom = d["geometry"]
    _keys(geom, "length_m", "area_m2", "faces_m")
    _number(geom["length_m"], "rod length", positive=True)
    _number(geom["area_m2"], "cross-sectional area", positive=True)
    faces = geom["faces_m"]
    _check(type(faces) is list and 2 <= len(faces) <= limits["max_cells"] + 1, "coordinate or cell budget")
    for x in faces:
        _number(x, "face coordinate")
    _check(faces[0] == 0.0 and faces[-1] == geom["length_m"] and all(a < b for a,b in zip(faces,faces[1:])),
           "strictly increasing faces spanning rod")
    regions = d["regions"]
    _check(type(regions) is list and 1 <= len(regions) < len(faces), "ordered material regions")
    names = set()
    previous = 0.0
    for region in regions:
        _keys(region, "id", "left_m", "right_m", "k_W_m_K", "C_J_m3_K")
        name = region["id"]
        _check(type(name) is str and re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name) and name not in names,
               "material region identity")
        names.add(name)
        _number(region["left_m"], "region left endpoint")
        _number(region["right_m"], "region right endpoint")
        _number(region["k_W_m_K"], "material conductivity", positive=True)
        _number(region["C_J_m3_K"], "volumetric heat capacity", positive=True)
        _check(region["left_m"] == previous and region["right_m"] in faces and region["right_m"] > previous,
               "contiguous ordered, face-aligned material interfaces")
        previous = region["right_m"]
    _check(previous == faces[-1], "complete material coverage")
    boundary = d["boundaries"]
    _keys(boundary, "left", "right", "lateral", "interfaces")
    _word(boundary["lateral"], ("INSULATED",), "lateral boundary")
    _word(boundary["interfaces"], ("PERFECT_CONTACT",), "material interface")
    for end in ("left", "right"):
        side = boundary[end]
        _check(type(side) is dict and "kind" in side, "end boundary")
        _word(side["kind"], ("DIRICHLET",), "end boundary model")
        _keys(side, "kind", "temperature_K")
        _number(side["temperature_K"], "absolute boundary temperature", positive=True)
    physics = d["physics"]
    _check(type(physics) is dict and "mode" in physics, "thermal physics")
    _word(physics["mode"], ("STEADY",), "thermal evolution mode")
    _keys(physics, "mode", "initial", "source")
    _word(physics["source"], ("ZERO",), "steady source")
    _check(physics["initial"] == "NOT_APPLICABLE", "steady initial condition")
    schedule = d["schedule"]
    _keys(schedule, "observations_s", "steps")
    _check(schedule["observations_s"] == [] and type(schedule["steps"]) is int and schedule["steps"] == 0,
           "steady schedule")
    return binding(d)
