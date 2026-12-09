"""Fixed unequal-diffusivity and equal-control full two-dimensional finite-volume trials."""
from pathlib import Path

from asc.numerical_arrays import quantity_array
from asc.registered_results import checked_json
from asc.thermal_problem import validate_problem
from trials.nonseparable_heat import cell_observables

FIXTURE = Path(__file__).with_name("unequal_diffusivity_v1.json")
REGISTERED = "7710a4627ada2d2083b8674f9d60dd73163faf0eab5124c2c22adc91c10cb11f"


def _case(operation):
    spec = checked_json(FIXTURE, 4257, REGISTERED)
    if type(operation) is not str or operation not in spec["operations"]:
        raise ValueError("unknown fixed thermal selector")
    entry = spec["operations"][operation]
    descriptor = spec[entry["descriptor"]]
    return spec, descriptor, entry["index"], validate_problem(descriptor)


def validate_case(operation):
    """Check exact registered input and selected descriptor without allocating the mesh or launching."""
    _case(operation)


def run(operation):
    """Solve the registered mesh with piecewise capacity and source, then verify its observables."""
    from tools.verify_unequal_diffusivity import verify

    spec, descriptor, case, digest = _case(operation)
    result = {
        "schema": spec["result_schema"], "operation": operation, "status": "PASS",
        "empirical_validation": spec["empirical_validation"], "fixture_id": spec["id"],
        "fixture_sha256": REGISTERED, "descriptor_schema": descriptor["schema"],
        "descriptor_sha256": digest, **cell_observables(descriptor, case),
    }
    verify(result, operation)
    return result


def cancel_probe(acknowledge):
    """Send the computed 4-by-4 field and four oriented strip powers after the first CN step."""
    operation = "unequal_space_1"
    spec, descriptor, case, digest = _case(operation)

    def after_step(time, temperature, powers):
        acknowledge({
            "schema": "ASC-UNEQUAL-STEP-1", "operation": operation, "fixture_id": spec["id"],
            "fixture_sha256": REGISTERED, "descriptor_sha256": digest, "completed_steps": 1,
            "time_s": time, "temperature": quantity_array([4, 4], ["y", "x"], temperature.ravel().tolist(), "K"),
            "contact_power_left_to_right": quantity_array([4], ["y"], powers.tolist(), "W"),
        })
        raise RuntimeError("thermal cancellation returned to solver")

    cell_observables(descriptor, case, after_step)
    raise RuntimeError("thermal first-step callback missed")
