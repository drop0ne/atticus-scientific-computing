"""X44 isolated developer proposals and detached restoration of a single terminal.

The source digest binds the execution manifest including revision and runtime.
A controller verifies the invocation independently. This module never issues
receipts and has no storage, continuation or dispatch interface.
"""
import hashlib
import re

from asc.x44_kernel import BlockRefusal, condition, validate_request
from asc.large_wire import WireRefusal, check_size, decode, digest, encode, require


_RESOURCE = {"SIZE", "DEPTH", "CONTAINER_LIMIT", "ARRAY_LIMIT",
             "OBJECT_LIMIT", "NUMBER_LIMIT", "RESOURCE"}
_PLAN_IDS = {"request", "authorized", "source", "runtime"}
_RECEIPT_IDS = {"plan", "launch", "source", "compare", "row", "history", "event", "terminal"}


def _category(code):
    if code in _RESOURCE:
        return "RESOURCE"
    if code in {"SOURCE_PIN", "REQUEST_PIN"}:
        return "TRUST"
    return "REPRESENTABILITY" if code == "UNREPRESENTABLE" else "DOMAIN"


def _pin(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _matches(raw, pin, code):
    check_size(raw)
    require(_pin(pin) and hashlib.sha256(raw).hexdigest() == pin, code)


def _law(family, exact):
    """Align the exact location and both scatter axes by name."""
    names = exact["coordinates"]
    order = sorted(range(len(names)), key=names.__getitem__)
    return digest(["ASC-LARGE-LAW-1", family, exact["df"], sorted(names),
                   [exact["location"][i] for i in order],
                   [[exact["scatter"][i][j] for j in order] for i in order]])


def _event(request, terminal, source, law):
    ordered = [item.copy() for item in request["observations"]]
    # Normalize only the mathematical set. Request and history retain signs.
    by_name = sorted((item.copy() for item in ordered), key=lambda x: x["coordinate"])
    for item in by_name:
        if item["value"] == "8000000000000000":
            item["value"] = "0000000000000000"
    event = dict(schema="ASC-X44-EVENT-1", source=source, root=digest(request["parent"]),
                 observations=ordered, request=digest(request), terminal=digest(terminal),
                 observation_set_id=digest(["ASC-LARGE-OBS-SET-2", by_name]), law=law)
    event["history"] = digest(["ASC-X44-DIRECT-1", event])
    return event


def _check_terminal(request, terminal):
    require(type(terminal) is dict and set(terminal) == {"schema", "words"} and
            terminal["schema"] == "ASC-LARGE-TERMINAL-1", "TERMINAL_SCHEMA")
    result = terminal["words"]
    parent = request["parent"]
    observed = {item["coordinate"] for item in request["observations"]}
    retained = [x for x in parent["coordinates"] if x not in observed]
    n = len(retained)
    fields = {"coordinates", "df", "location", "schur", "scatter", "covariance"}
    require(type(result) is dict and set(result) == fields and
            result["coordinates"] == retained, "TERMINAL_SCHEMA")
    df, nu = parent["df"], result["df"]
    require(nu is None if df is None else type(nu) is int and nu == df + len(observed),
            "TERMINAL_SCHEMA")

    def valid_row(row):
        return (type(row) is list and len(row) == n and
                all(type(w) is str and re.fullmatch("[0-9a-f]{16}", w)
                    and w[:3] not in ("7ff", "fff") for w in row))

    require(valid_row(result["location"]), "TERMINAL_SCHEMA")
    for field in ("schur", "scatter", "covariance"):
        matrix = result[field]
        require(type(matrix) is list and len(matrix) == n and
                all(valid_row(row) for row in matrix), "TERMINAL_SCHEMA")


def propose(raw, presented, request_pin, source_pin):
    """Evaluate a trusted synthetic request with separately held pins.

    Supply canonical request bytes and the measured execution manifest hash.
    Return an OK proposal or a REFUSED record with no partial terminal.
    Internal invariant failures propagate to the supervisor.
    """
    try:
        check_size(raw)
        require(_pin(source_pin) and _pin(presented) and source_pin == presented,
                "SOURCE_PIN")
        _matches(raw, request_pin, "REQUEST_PIN")
        request = decode(raw)
        answer = condition(request)
    except (WireRefusal, BlockRefusal) as error:
        row = dict(status="REFUSED", guard=str(error), category=_category(str(error)))
        if hasattr(error, "meter"):
            row["meter"] = error.meter
        return row

    require(encode(request) == raw, "INPUT_MUTATION")
    direct = answer["direct"]
    terminal = dict(schema="ASC-LARGE-TERMINAL-1", words=direct["words"])
    _check_terminal(request, decode(encode(terminal)))
    law = _law(request["parent"]["family"], direct["exact"])
    event = _event(request, terminal, source_pin, law)
    require(decode(encode(event)) == event, "EVENT_FRAME")
    return dict(status="OK", terminal=terminal, event=event, **answer)


def _anchors(plan_bytes, receipt_bytes, head):
    require(type(plan_bytes) is bytes and type(receipt_bytes) is bytes, "ANCHOR")
    _matches(receipt_bytes, head, "HEAD")
    plan, receipt = decode(plan_bytes), decode(receipt_bytes)
    require(type(plan) is dict and set(plan) == _PLAN_IDS | {"index", "alter_source", "schema"} and
            plan["schema"] == "ASC-X44-PLAN-1" and
            all(_pin(plan[k]) for k in _PLAN_IDS), "ANCHOR")
    require(type(receipt) is dict and set(receipt) == _RECEIPT_IDS | {"schema"} and
            receipt["schema"] == "ASC-X44-RECEIPT-1" and
            all(_pin(receipt[k]) for k in _RECEIPT_IDS), "ANCHOR")
    require(type(plan["index"]) is int and 0 <= plan["index"] < 1024 and
            plan["alter_source"] is False and plan["request"] == plan["authorized"] and
            plan["source"] == receipt["source"] and digest(plan) == receipt["plan"], "PLAN")
    return plan, receipt


def restore(raw_request, raw_terminal, raw_event, *, trusted_plan, trusted_receipt,
            expected_head):
    """Return one previously reviewed terminal from five frames and a head.

    Supply the current per-case receipt SHA-256 from an independently
    authenticated register. The reviewer binds launch, row, comparison and
    exact law. This readback checks their detached bindings without solving
    again. A caller controlling both evidence and anchors can forge both.
    """
    plan, receipt = _anchors(trusted_plan, trusted_receipt, expected_head)
    _matches(raw_request, plan["request"], "REQUEST_PIN")
    _matches(raw_terminal, receipt["terminal"], "TERMINAL")
    _matches(raw_event, receipt["event"], "EVENT")
    request = decode(raw_request)
    validate_request(request)
    terminal = decode(raw_terminal)
    _check_terminal(request, terminal)
    event = decode(raw_event)
    require(type(event) is dict and _pin(event.get("law")), "EVENT")
    expected = _event(request, terminal, plan["source"], event["law"])
    require(raw_event == encode(expected) and expected["history"] == receipt["history"], "EVENT")
    return terminal
