"""Bounded rectangular binary64 arrays for the fixed native scientific trials."""
import hashlib
import json
import math

SCHEMA = "ASC-F64-ARRAY-1"
AXES = {"equation", "unknown", "rhs", "component", "time", "space", "x", "y"}


def binding(obj):
    """Hash canonical finite ASCII JSON, using sorted keys and compact separators."""
    data = json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def _layout(shape, axes, values, allowed_axes):
    if (type(shape) is not list or type(axes) is not list or type(values) is not list
            or len(shape) != len(axes) or len(shape) > 3
            or any(type(n) is not int or not 1 <= n <= 64 for n in shape)
            or any(type(axis) is not str or axis not in allowed_axes for axis in axes)
            or len(axes) != len(set(axes)) or math.prod(shape) > 4096
            or math.prod(shape) != len(values)):
        raise ValueError("ARRAY_LAYOUT")


def _encode(shape, axes, values, schema, allowed_axes):
    """Encode one dimensionless binary64 array using the selected axis vocabulary."""
    _layout(shape, axes, values, allowed_axes)
    numbers = []
    for v in values:
        if type(v) not in (int, float):
            raise ValueError("ARRAY_VALUE")
        try:
            x = float(v)
        except OverflowError:
            raise ValueError("ARRAY_VALUE") from None
        if not math.isfinite(x) or (type(v) is int and int(x) != v):
            raise ValueError("ARRAY_VALUE")
        numbers.append(x if x else 0.0)
    return {"schema": schema, "dtype": "float64", "units": "1",
            "shape": shape.copy(), "axes": axes.copy(), "values": numbers}


def _decode(obj, axes, schema, allowed_axes):
    """Decode one array under its exact registered schema and axis vocabulary."""
    if (type(obj) is not dict or set(obj) != {"schema", "dtype", "units", "shape", "axes", "values"}
            or obj["schema"] != schema or obj["dtype"] != "float64" or obj["units"] != "1"
            or obj["axes"] != axes):
        raise ValueError("ARRAY_CONTRACT")
    shape, values = obj["shape"], obj["values"]
    _layout(shape, obj["axes"], values, allowed_axes)
    for x in values:
        if type(x) is not float or not math.isfinite(x) or (x == 0.0 and math.copysign(1.0, x) < 0):
            raise ValueError("ARRAY_VALUE")
    return shape.copy(), values.copy()


def array(shape, axes, values):
    """Encode an in-bounds dimensionless scalar or row-major tensor, canonicalizing zero."""
    return _encode(shape, axes, values, SCHEMA, AXES)


def unpack(obj, axes):
    """Validate physical dimension, ordered axes, shape and canonical binary64 values."""
    return _decode(obj, axes, SCHEMA, AXES)


QUANTITY_SCHEMA = "ASC-SI-ARRAY-1"
SI_UNITS = {"m", "s", "K", "J", "W"}


def quantity_array(shape, axes, values, unit):
    """Encode an SI quantity on ordered axes with the bounded row-major binary64 layout."""
    if type(unit) is not str or unit not in SI_UNITS:
        raise ValueError("QUANTITY_UNIT")
    result = array(shape, axes, values)
    return {**result, "schema": QUANTITY_SCHEMA, "units": unit}


def unpack_quantity(obj, axes, unit):
    """Validate the declared SI unit and return the shape and finite canonical values."""
    if (type(obj) is not dict or obj.get("schema") != QUANTITY_SCHEMA or
            type(unit) is not str or unit not in SI_UNITS or obj.get("units") != unit):
        raise ValueError("QUANTITY_CONTRACT")
    return unpack({**obj, "schema": SCHEMA, "units": "1"}, axes)


def _dot_enclosure(row, vector, offset):
    lo = hi = offset
    for a, x in zip(row, vector, strict=True):
        if a == 0 or x == 0:
            continue
        prod = a*x
        lo = math.nextafter(lo + math.nextafter(prod, -math.inf), -math.inf)
        hi = math.nextafter(hi + math.nextafter(prod, math.inf), math.inf)
        if not math.isfinite(lo) or not math.isfinite(hi):
            raise ValueError("INTERVAL_OVERFLOW")
    return lo, hi


def matvec_bounds(a, x, *, subtract=None):
    """Enclose A*x (or A*x-b) row by row for dimensionless finite binary64 inputs."""
    (m, n), av = unpack(a, ["equation", "unknown"])
    shape, xv = unpack(x, ["unknown"])
    if shape != [n]:
        raise ValueError("MATVEC_SHAPE")
    offsets = [0.] * m
    if subtract is not None:
        b_shape, b = unpack(subtract, ["equation"])
        if b_shape != [m]:
            raise ValueError("MATVEC_SHAPE")
        offsets = [-v for v in b]
    bounds = [_dot_enclosure(av[i*n:(i+1)*n], xv, offsets[i]) for i in range(m)]
    return {"lower": array([m], ["equation"], [lo for lo, _ in bounds]),
            "upper": array([m], ["equation"], [hi for _, hi in bounds])}


def vector_inf_norm(obj, axis):
    """Return the exact binary64 infinity norm of a dimensionless one-axis vector."""
    _, values = unpack(obj, [axis])
    return array([], [], [max(map(abs, values))])
