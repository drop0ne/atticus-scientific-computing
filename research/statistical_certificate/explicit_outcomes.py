"""Strict retrospective secondary comparison for REV-R46-003.

Use classify(rows) only on the authenticated developer archive reconstruction.
For example, classify([]) raises EvidenceError("INVENTORY"). No file or ASC
imports. No producer, routing, fallback or statistical acceptance. The fixed
digest authenticates the order and content of all 386 enrolled observations
including 89 exclusions. The independent reconstruction binds original source,
ordinal, launch, request, explicit specialist body, observed disposition and
reason, factor eligibility, receipt and evidence digest. The historical guard
and category are observed. The finer failure stage comes from a separately
checked mathematical reference. Neither an absent event nor a missing success
is evidence of refusal.

Inputs are bounded, already decoded JSON trees from trusted readers that
reject duplicate keys. Hashing uses sorted compact ASCII JSON. Every pair
is classified only after the complete population passes. Work is linear in
input bytes plus the size of directed comparisons on these small matrices.
"""
from collections import defaultdict
from hashlib import sha256
from itertools import permutations
import json


class EvidenceError(ValueError):
    """Reject the entire comparison. No partial classification."""


# Detached from both the candidate classifier and the local record digests.
_ENROLLMENT = "ab94253b1d5dfcbeb0a0df2dbe9cb02ecdf907db9f3b117fb453ef3f4bd111f7"


def _digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


def _require(ok, code):
    if not ok:
        raise EvidenceError(code)


def _validate(rows):
    _require(type(rows) is list and len(rows) == 386, "INVENTORY")
    seen, evidence = set(), []
    for row in rows:
        _require(set(row) == {"record", "evidence"}, "ENVELOPE")
        r = row["record"]
        _require(type(r["ordinal"]) is int and 0 <= r["ordinal"] < 488, "ORDINAL")
        for key in ("ordinal", "label", "request", "specialist_launch", "factor_launch"):
            identity = key, r[key]
            _require(identity not in seen, "DUPLICATE")
            seen.add(identity)
        body, status, reason = r["specialist"], r["observed_status"], r["refusal"]
        _require(body["status"] == status, "DISPOSITION")
        if status == "OK":
            _require(reason is None and not {"guard", "category", "refusal"}.intersection(body),
                     "CONTRADICTION")
            event = body["event"]
            _require(event["source"] == r["source"] and event["request"] == r["request"], "EVENT")
            _require(event["terminal"] == _digest(body["terminal"])
                     and body["terminal"]["words"] == body["direct"]["words"], "TERMINAL")
        elif status == "REFUSED":
            _require(set(body) == {"status", "category", "guard", "meter"} and type(reason) is dict,
                     "REFUSAL")
            _require(reason["category"] == body["category"] == "REPRESENTABILITY"
                     and reason["guard"] == body["guard"] == "UNREPRESENTABLE"
                     and reason["reference"]["stage"] in
                     ("parent_covariance", "location", "schur", "scatter", "terminal_covariance")
                     and reason["reference"]["why"] in ("nonzero_to_zero", "rounded_spd", "overflow"), "REASON")
        else:
            raise EvidenceError("STATUS")
        _require(type(r["eligible"]) is bool and type(r["rhs"]) is int, "ELIGIBILITY")
        if r["eligible"]:
            _require(r["rhs"] > 0 and type(r["system"]) is str, "ELIGIBILITY")
        else:
            _require(r["rhs"] == 0 and r["system"] is None, "EXCLUSION")
        _require(_digest(r) == row["evidence"], "DIGEST")
        evidence.append(row["evidence"])
    # Binds the expected ordinal even for refusals without their own event.
    _require(_digest(evidence) == _ENROLLMENT, "ENROLLMENT")


def _named(words):
    axes = words["coordinates"]
    values = {("df",): words["df"]}
    for i, a in enumerate(axes):
        values["location", a] = words["location"][i]
        for j, b in enumerate(axes):
            for k in ("schur", "scatter", "covariance"):
                values[k, a, b] = words[k][i][j]
    return values


def _compare(left, right):
    status = left["observed_status"], right["observed_status"]
    if status == ("REFUSED", "REFUSED"):
        return "paired_refusal"
    _require(status == ("OK", "OK"), "MIXED")
    a, b = (r["specialist"]["terminal"]["words"] for r in (left, right))
    if _named(a) != _named(b):
        return "numerical_difference"
    if a == b:
        return "same_storage_distinct_provenance"
    if all(a[k] == b[k] for k in a if k != "coordinates"):
        return "coordinate_only"
    return "equivalent_after_alignment"


def classify(rows):
    """Return ordered [from, to, class] triples, or fail the whole cohort."""
    try:
        _validate(rows)
        groups = defaultdict(list)
        for row in rows:
            r = row["record"]
            if r["eligible"]:
                groups[r["system"]].append(r)
        return [[a["ordinal"], b["ordinal"], _compare(a, b)]
                for key in sorted(groups) for a, b in permutations(groups[key], 2)]
    except EvidenceError:
        raise
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        raise EvidenceError("MALFORMED") from exc
