"""Bounded R42 sidecar encoding and structural checks for trusted synthetic laws.

Decoding alone establishes neither mathematical validity nor authority. The
caller must independently bind source, anchor and descriptors and replay every
transition. All wire refusals are ValueError (including ContractError).
"""
import hashlib
import json
import math
import re
import struct

from asc.contracts import (ContractError, bounded_json_int, reject_number,
                           require, unique_object)

SCHEMA = "ASC-CONDITIONAL-PROVENANCE-DRAFT-1"
MAX_BYTES = 16384
MAX_DEPTH = 8
_IDS = {"law_id", "descriptor_id", "history_id"}
_PARENT_IDS = {"parent_law_id", "parent_descriptor_id", "prior_history_id"}


def canonical(obj):
    """Encode a JSON value using the pinned v1 descriptor binding convention."""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def digest(obj):
    """Return H(obj) over canonical bytes, without a terminal newline."""
    return hashlib.sha256(canonical(obj)).hexdigest()


def word(value):
    """Encode a finite binary64 float, retaining the sign of zero."""
    require(type(value) is float and math.isfinite(value), "Expected finite binary64 float")
    return struct.pack(">d", value).hex()


def real(encoded):
    """Decode exactly one lowercase finite binary64 word in network byte order."""
    _hex(encoded, 16, "binary64 word")
    require(encoded[:3] not in ("7ff", "fff"), "Nonfinite binary64 word")
    return struct.unpack(">d", bytes.fromhex(encoded))[0]


def _hex(value, width, field):
    require(type(value) is str and len(value) == width and re.fullmatch("[0-9a-f]+", value),
            f"Invalid lowercase hex {field}")


def _fields(obj, keys, label):
    require(type(obj) is dict and len(obj) == len(keys)
            and all(type(k) is str and k in keys for k in obj), f"Invalid {label} fields")


def _hashes(obj, keys):
    for key in sorted(keys):
        _hex(obj[key], 64, key)


def _name(name):
    require(type(name) is str and re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,31}", name),
            "Invalid coordinate identifier")


def validate_source(source):
    """Check source structure only. A well-formed CAPTURED claim still needs evidence."""
    hashes = {"closure_sha256", "runtime_fingerprint"}
    _fields(source, hashes | {"role", "revision", "tree"}, "source")
    require(type(source["role"]) is str and source["role"] in ("STATIC_VECTOR", "CAPTURED"),
            "Invalid source role")
    for key in ("revision", "tree"):
        _hex(source[key], 40, key)
    _hashes(source, hashes)


def validate_anchor(anchor):
    """Check a detached anchor's shape, without establishing its trust."""
    hashes = {"root_law_id", "root_descriptor_id", "source_sha256", "sidecar_sha256"}
    _fields(anchor, hashes | {"observations"}, "detached anchor")
    _hashes(anchor, hashes)
    observations = anchor["observations"]
    require(type(observations) is list and 1 <= len(observations) <= 2,
            "Invalid detached observation count")
    seen = set()
    for item in observations:
        _fields(item, {"coordinate", "value"}, "observation")
        _name(item["coordinate"])
        require(item["coordinate"] not in seen, "Repeated observation coordinate")
        seen.add(item["coordinate"])
        real(item["value"])


def _vector(values, n, label):
    require(type(values) is list and len(values) == n, f"Invalid {label} shape")
    return [real(value) for value in values]


def _law(law, n):
    _fields(law, {"coordinates", "units", "family", "df", "location", "scatter"}, "law")
    names = law["coordinates"]
    require(type(names) is list and len(names) == n, "Invalid coordinate dimension")
    for name in names:
        _name(name)
    require(len(set(names)) == n, "Duplicate coordinate identifier")
    require(law["units"] == "1", "Expected dimensionless units")
    df = law["df"]
    if law["family"] == "GAUSSIAN":
        require(df is None, "Gaussian df must be null")
    else:
        require(law["family"] == "STUDENT_T", "Unknown law family")
        require(type(df) is int and 1 <= df <= 1000, "Invalid Student df")
    _vector(law["location"], n, "location")
    scatter = law["scatter"]
    require(type(scatter) is list and len(scatter) == n, "Invalid scatter shape")
    matrix = [_vector(row, n, "scatter") for row in scatter]
    require(all(matrix[i][j] == matrix[j][i] for i in range(n) for j in range(i)),
            "Asymmetric scatter")


def _check_depth(text):
    """Bound container depth before JSON allocation. json.loads checks syntax."""
    depth = 0
    quoted = escaped = False
    for char in text:
        if escaped:
            escaped = False
        elif quoted and char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted and char in "[{":
            depth += 1
            require(depth <= MAX_DEPTH, "Sidecar nesting limit exceeded")
        elif not quoted and char in "]}":
            depth -= 1
            require(depth >= 0, "Unexpected closing container")


def decode(raw):
    """Parse one canonical ASCII sidecar (at most 16 KiB, eight containers deep)."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "Invalid sidecar byte length")
    try:
        text = raw.decode("ascii")
        _check_depth(text)
        record = json.loads(text, object_pairs_hook=unique_object, parse_int=bounded_json_int,
                            parse_float=reject_number, parse_constant=reject_number)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Malformed ASCII JSON sidecar") from exc
    require(canonical(record) == raw, "Noncanonical sidecar bytes")
    _fields(record, {"schema", "source", "root", "steps"}, "sidecar")
    require(record["schema"] == SCHEMA, "Unsupported sidecar schema")
    validate_source(record["source"])
    root = record["root"]
    _fields(root, _IDS | {"law"}, "root")
    _hashes(root, _IDS)
    _law(root["law"], 3)
    steps = record["steps"]
    require(type(steps) is list and 1 <= len(steps) <= 2, "Invalid sidecar step count")
    for index, step in enumerate(steps):
        _fields(step, _IDS | _PARENT_IDS | {"law", "coordinate", "value"}, "step")
        _hashes(step, _IDS | _PARENT_IDS)
        _name(step["coordinate"])
        real(step["value"])
        _law(step["law"], 2 - index)
    return record
