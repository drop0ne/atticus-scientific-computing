"""Strict byte, reference and recursive result contracts for the fixed R39 trials."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

from asc.contracts import require, unique_object

_SHAPES = Path(__file__).resolve().parents[1] / "trials/unequal_copula_result_shapes_v1.json"


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def _reject(value):
    raise ValueError("Nonfinite JSON constant")


def _float(token):
    value = float(token)
    require(math.isfinite(value) and (value != 0 or math.copysign(1.0, value) > 0),
            "Noncanonical binary64")
    return value


def _integer(token):
    require(len(token) <= 20, "Integer exceeds registered domain")
    value = int(token)
    require(-(1 << 63) <= value < 1 << 64, "Integer exceeds registered domain")
    return value


def decode_result(raw, limit):
    """Parse original ASCII payload bytes only within the selected operation's byte limit."""
    require(type(raw) is bytes and type(limit) is int and 0 < len(raw) <= limit,
            "Result byte ceiling")
    try:
        obj = json.loads(raw.decode("ascii"), object_pairs_hook=unique_object, parse_float=_float,
                         parse_int=_integer, parse_constant=_reject)
        require(type(obj) is dict and canonical(obj) == raw, "Noncanonical result encoding")
    except (RecursionError, UnicodeError) as exc:
        raise ValueError("Invalid bounded result encoding") from exc
    return obj


def checked_json(path, size, digest):
    """Verify immutable input bytes (including any final newline) before decoding them."""
    with path.open("rb") as handle:
        raw = handle.read(size + 1)
    require(len(raw) == size and hashlib.sha256(raw).hexdigest() == digest, "Input byte identity")
    return json.loads(raw.decode("ascii"), object_pairs_hook=unique_object, parse_constant=_reject)


@lru_cache(maxsize=1)
def _shapes():
    return checked_json(_SHAPES, 22939, "addf4c7660699cc8b8a805149ba8aece5ede9e9b87407900c0c6d8622e378ab6")


def _check(value, shape):
    if type(shape) is str:
        if shape == "float64":
            require(type(value) is float and math.isfinite(value)
                    and (value != 0 or math.copysign(1.0, value) > 0), "Expected canonical binary64")
        elif shape == "integer":
            require(type(value) is int and -(1 << 63) <= value < 1 << 64, "Expected exact integer")
        else:
            require(type(value) is {"string": str, "boolean": bool, "null": type(None)}[shape],
                    "Incorrect primitive type")
    elif "object" in shape:
        fields = shape["object"]
        require(type(value) is dict and value.keys() == fields.keys(), "Incorrect result fields")
        for key, child in fields.items():
            _check(value[key], child)
    elif "tuple" in shape:
        require(type(value) is list and len(value) == len(shape["tuple"]), "Incorrect tuple length")
        for item, child in zip(value, shape["tuple"], strict=True):
            _check(item, child)
    else:
        require(type(value) is list and len(value) == shape["length"], "Incorrect array length")
        for item in value:
            _check(item, shape["items"])


def check_result_shape(report, operation):
    """Check every field and array element under the operation-specific immutable shape."""
    shapes = _shapes()
    require(type(operation) is str and operation in shapes["selectors"], "Unknown registered selector")
    require(type(report) is dict and report.get("operation") == operation
            and report.get("status") == "PASS", "Result status or selector")
    _check(report, shapes["definitions"][shapes["selectors"][operation]])
