"""Independent checks for fixed, positive-x, face-aligned thermal rod captures."""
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


def verify(result, operation=None):
    """Verify the exact registered selector, units, placement, closed-form field and balances."""
    require(type(result) is dict, "thermal result must be an object")
    op = result.get("operation") if operation is None else operation
    require(op == "layered_steady", "unknown registered thermal selector")
    return _steady(result)
