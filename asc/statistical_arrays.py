"""Versioned dimensionless statistical arrays subject to ASC's shared binary64 bounds."""
from .numerical_arrays import _decode, _encode

SCHEMA = "ASC-STAT-F64-1"
AXES = frozenset({"draw", "variable", "covariable", "from_state", "to_state"})


def statistical_array(shape, axes, values):
    """Encode finite binary64 values on unique, ordered statistical axes in row-major order."""
    return _encode(shape, axes, values, SCHEMA, AXES)


def unpack_statistical(obj, axes):
    """Return the validated shape and actual data under the versioned statistical schema."""
    return _decode(obj, axes, SCHEMA, AXES)
