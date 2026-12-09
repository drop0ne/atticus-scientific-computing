"""Finite, source-bound three-layer thermal rod selectors."""
from pathlib import Path

from asc.numerical_arrays import binding, quantity_array
from asc.registered_results import checked_json
from asc.thermal_control_volume import LayeredRod
from asc.thermal_problem import validate_problem

FIXTURE = Path(__file__).with_name("layered_thermal_v1.json")
REGISTERED = "4b1274f91878c6284d46b3cf626b17721c4d8157ded115fe1f11557764671b21"


def _case(operation):
    if type(operation) is not str or operation != "layered_steady":
        raise ValueError("unknown layered thermal selector")
    spec = checked_json(FIXTURE, 2077, REGISTERED)
    return spec, validate_problem(spec["descriptor"])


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


def run(operation):
    """Run only the fixed registered trial, returning bounded SI observables after verification."""
    from tools.verify_layered_thermal import verify

    spec, desc_hash = _case(operation)
    result = {
        "schema": spec["result_schema"], "operation": operation, "status": "PASS", "scope": spec["scope"],
        "empirical_validation": spec["empirical_validation"], "fixture_sha256": REGISTERED,
        "descriptor_sha256": desc_hash, **_steady(LayeredRod(spec["descriptor"])),
    }
    verify(result, operation)
    return result
