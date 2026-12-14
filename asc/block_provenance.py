"""Developer-only instantaneous two-coordinate proposals and wire restoration.

The caller supplies externally held authority. A proposal never issues a
receipt. Restoration checks the exact output of a separately reviewed event
without repeating the scientific calculation. No continuation or persistence.
"""
import hashlib
import re

from asc.block_conditioning import BlockRefusal, condition_block, validate_request
from asc.block_wire import WireRefusal, check_size, decode, digest, encode, require


_KIND = "SIMULTANEOUS_BLOCK"
_EVENT = "ASC-BLOCK-PROVENANCE-1"
_EVENT_IDS = {"root_law_id", "parent_law_id", "root_descriptor_id",
              "parent_descriptor_id", "observation_set_id", "request_id", "law_id",
              "descriptor_id", "source_sha256", "history_id"}
_SOURCE_IDS = {"source_sha256", "runtime_sha256"}
_PLAN_IDS = _SOURCE_IDS | {"root_descriptor_id", "request_id", "schedule_id"}
_RECEIPT_IDS = _SOURCE_IDS | {"plan_id", "invocation_id", "comparison_id",
                              "descriptor_id", "history_id", "event_id"}
_RESOURCE = {"SIZE", "DEPTH", "CONTAINER_LIMIT", "ARRAY_LIMIT", "OBJECT_LIMIT",
             "NUMBER_LIMIT", "RESOURCE"}


def _pin(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _matches(raw, pin, guard):
    check_size(raw)
    require(_pin(pin) and hashlib.sha256(raw).hexdigest() == pin, guard)


def _law_id(parent, body):
    """Project a stored law in sorted axis order. Normalize signed zeros here only."""
    def canonical_zero(word):
        return "0" * 16 if word == "8000000000000000" else word

    names = body["coordinates"]
    order = sorted(range(len(names)), key=names.__getitem__)
    law = dict(coordinates=sorted(names), units=parent["units"], family=parent["family"],
               df=body["df"], location=[canonical_zero(body["location"][i]) for i in order],
               scatter=[[canonical_zero(body["scatter"][i][j]) for j in order] for i in order])
    return digest(["ASC-LAW-1", law])


def _event(request, result, source):
    parent = request["parent"]
    root_id = _law_id(parent, parent)
    root_descriptor = digest(parent)
    observations = [pair.copy() for pair in request["observations"]]
    by_axis = sorted(observations, key=lambda item: item["coordinate"])
    event = dict(schema=_EVENT, kind=_KIND, root_law_id=root_id, parent_law_id=root_id,
                 root_descriptor_id=root_descriptor, parent_descriptor_id=root_descriptor,
                 observations=observations, observation_set_id=digest(["ASC-OBS-SET-1", by_axis]),
                 request_id=digest(request), law_id=_law_id(parent, result),
                 descriptor_id=digest(result), source_sha256=source)
    event["history_id"] = digest(["ASC-BLOCK-HISTORY-1", event])
    return event


def _check_result(request, result):
    parent = request["parent"]
    observed = {pair["coordinate"] for pair in request["observations"]}
    retained = [name for name in parent["coordinates"] if name not in observed]
    n = len(retained)
    df = parent["df"]
    fields = {"coordinates", "df", "location", "schur", "scatter", "covariance"}
    require(type(result) is dict and set(result) == fields and
            result["coordinates"] == retained, "RESULT_SCHEMA")
    nu = result["df"]
    require(nu is None if df is None else type(nu) is int and nu == df + 2,
            "RESULT_SCHEMA")

    def valid_row(row):
        return (type(row) is list and len(row) == n and
                all(type(w) is str and re.fullmatch("[0-9a-f]{16}", w) and
                    w[:3] not in ("7ff", "fff") for w in row))

    require(valid_row(result["location"]), "RESULT_SCHEMA")
    for field in ("schur", "scatter", "covariance"):
        matrix = result[field]
        require(type(matrix) is list and len(matrix) == n and
                all(valid_row(row) for row in matrix), "RESULT_SCHEMA")


def _check_event(event):
    require(type(event) is dict and set(event) == _EVENT_IDS | {"schema", "kind", "observations"}
            and event["schema"] == _EVENT and all(_pin(event[k]) for k in _EVENT_IDS),
            "EVENT_SCHEMA")
    require(event["kind"] == _KIND, "KIND")


def _category(code):
    if code in _RESOURCE:
        return "RESOURCE"
    if code in {"SOURCE_PIN", "REQUEST_PIN"}:
        return "TRUST"
    if code == "UNREPRESENTABLE":
        return "REPRESENTABILITY"
    return "DOMAIN"


def produce_block(raw_request, source_sha256, *, request_pin, source_pin):
    """Return an OK proposal or a REFUSED record with category and guard.

    Pins refer to immutable request bytes and the reviewed source/runtime
    manifest. The controller verifies the actual invocation separately.
    Numerical errors outside the specified refusal classes propagate.
    """
    try:
        check_size(raw_request)
        require(_pin(source_sha256) and _pin(source_pin) and source_sha256 == source_pin,
                "SOURCE_PIN")
        _matches(raw_request, request_pin, "REQUEST_PIN")
        request = decode(raw_request)
        answer = condition_block(request)
    except (WireRefusal, BlockRefusal) as exc:
        refusal = dict(status="REFUSED", category=_category(str(exc)), guard=str(exc))
        if hasattr(exc, "meter"):
            refusal["meter"] = exc.meter
        return refusal

    # A malformed output or input mutation is a producer failure, never a
    # scientific refusal. Keep these checks outside the refusal handler.
    require(encode(request) == raw_request, "INPUT_MUTATION")
    result = answer["direct"]["words"]
    _check_result(request, decode(encode(result)))
    event = _event(request, result, source_sha256)
    _check_event(decode(encode(event)))
    return dict(status="OK", event=event, **answer)


def _anchors(plan_raw, receipt_raw, head):
    require(type(plan_raw) is bytes and type(receipt_raw) is bytes, "ANCHOR")
    plan, receipt = decode(plan_raw), decode(receipt_raw)
    require(type(plan) is dict and set(plan) == _PLAN_IDS | {"schema", "kind", "depth"}
            and plan["schema"] == "ASC-BLOCK-PLAN-1"
            and all(_pin(plan[k]) for k in _PLAN_IDS), "ANCHOR")
    require(type(receipt) is dict and set(receipt) == _RECEIPT_IDS | {"schema"}
            and receipt["schema"] == "ASC-BLOCK-RECEIPT-1"
            and all(_pin(receipt[k]) for k in _RECEIPT_IDS), "ANCHOR")
    _matches(receipt_raw, head, "HEAD")
    require(plan["kind"] == _KIND and type(plan["depth"]) is int and plan["depth"] == 1,
            "SCOPE")
    require(digest(plan) == receipt["plan_id"] and
            all(plan[key] == receipt[key] for key in _SOURCE_IDS), "PLAN")
    return plan, receipt


def restore_block(raw_request, raw_result, raw_event, *, trusted_plan, trusted_receipt,
                  expected_head):
    """Return terminal words after checking a detached current-head binding.

    Supply five canonical byte frames and a separate lowercase SHA-256 head
    from the reviewer. Missing authority or a mismatched identity raises
    ValueError. The caller authenticates these inputs outside the proposal
    store. Control of both proposal and reviewer state defeats that boundary.
    """
    plan, receipt = _anchors(trusted_plan, trusted_receipt, expected_head)
    _matches(raw_request, plan["request_id"], "REQUEST_PIN")
    request = decode(raw_request)
    validate_request(request)
    require(digest(request["parent"]) == plan["root_descriptor_id"], "ROOT")
    require(digest(request["observations"]) == plan["schedule_id"], "SCHEDULE")

    result = decode(raw_result)
    _check_result(request, result)
    _matches(raw_result, receipt["descriptor_id"], "TERMINAL")
    event = decode(raw_event)
    _check_event(event)
    require(raw_event == encode(_event(request, result, plan["source_sha256"])), "EVENT")
    require(event["history_id"] == receipt["history_id"] and
            digest(event) == receipt["event_id"], "EVENT")
    return result
