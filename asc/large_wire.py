"""Canonical R44 developer framing, adapted from the ASC R43 block wire.

The nine-slot scan limit is specific to this version. No change to R43.
This layer checks the physical encoding. The caller must also check the
particular record schema and authority. It does not parse exact diagnostics.
"""
import hashlib
import json
import math


MAX_BYTES = 16384
MAX_DEPTH = 8


class WireRefusal(ValueError):
    """A malformed or out-of-budget frame, or a rejected record binding."""


def require(predicate, guard):
    """Raise the registered refusal code without including the supplied data."""
    if not predicate:
        raise WireRefusal(guard)


def encode(obj):
    """Return the canonical ASCII encoding of an already bounded plain value."""
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def digest(obj):
    """Hash a bounded plain value using the block record convention."""
    return hashlib.sha256(encode(obj)).hexdigest()


def check_size(raw):
    """Bound work before any digesting, scanning or text conversion."""
    require(type(raw) is bytes, "TYPE")
    require(len(raw) <= MAX_BYTES, "SIZE")


def _preflight(raw):
    """Bound all containers in one linear scan before creating a JSON tree."""
    check_size(raw)
    require(raw.isascii(), "ASCII")
    frames = []
    quoted = escaped = False
    count = 0
    for byte in raw:
        if quoted:
            if escaped:
                escaped = False
            elif byte == 92:  # backslash
                escaped = True
            elif byte == 34:
                quoted = False
        elif byte == 34:
            quoted = True
        elif byte in (91, 123):  # [ or {
            require(len(frames) < MAX_DEPTH, "DEPTH")
            count += 1
            require(count <= 128, "CONTAINER_LIMIT")
            # Retain the prospectively registered lexical ceiling.
            frames.append([byte, 0])
        elif byte in (93, 125):  # ] or }
            require(frames and frames.pop()[0] + 2 == byte, "JSON")
        elif byte == 44 and frames:
            frames[-1][1] += 1
            kind, commas = frames[-1]
            if kind == 91:
                require(commas < 9, "ARRAY_LIMIT")
            else:
                require(commas < 16, "OBJECT_LIMIT")
    require(not quoted and not frames, "JSON")


def _object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "DUPLICATE_KEY")
    return result


def _integer(token):
    require(len(token) <= 4 + token.startswith("-"), "NUMBER_LIMIT")
    return int(token)


def _float(token):
    # Bound decimal tokens before the strict integer df check.
    require(len(token) <= 8, "NUMBER_LIMIT")
    value = float(token)
    require(math.isfinite(value), "NUMBER")
    return value


def _constant(token):
    raise WireRefusal("NUMBER")


def decode(raw):
    """Decode a single canonical frame. No record or authorization is implied."""
    _preflight(raw)
    try:
        value = json.loads(raw.decode("ascii"), object_pairs_hook=_object,
                           parse_int=_integer, parse_float=_float, parse_constant=_constant)
    except json.JSONDecodeError as exc:
        raise WireRefusal("JSON") from exc
    require(encode(value) == raw, "CANONICAL")
    return value
