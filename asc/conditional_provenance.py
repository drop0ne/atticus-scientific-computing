"""Trusted developer proposal and replay of a dimensionless 3→2→1 chain.

The v1 APIs remain unchanged. A proposal cannot confer its own approval.
verify() checks data against inputs from a trusted caller, not execution history.
The qualification boundary additionally pins receipts and the running process.
"""
from asc.conditional_wire import (
    SCHEMA, canonical, decode, digest, validate_anchor, validate_source, word,
)
from asc.contracts import require
from asc.elliptical import condition_law, make_law


def _snapshot(descriptor):
    law = {k: descriptor[k] for k in ("coordinates", "units", "family", "df")}
    law["location"] = list(map(word, descriptor["location"]))
    law["scatter"] = [list(map(word, row)) for row in descriptor["scatter"]]
    return law


def _identifier(law):
    def project(value):
        return "0000000000000000" if value == "8000000000000000" else value

    names = law["coordinates"]
    order = sorted(range(len(names)), key=names.__getitem__)
    copy = dict(law, coordinates=sorted(names),
                location=[project(law["location"][i]) for i in order],
                scatter=[[project(law["scatter"][i][j]) for j in order] for i in order])
    return digest(["ASC-LAW-1", copy])


def _node(descriptor):
    law = _snapshot(descriptor)
    return dict(law=law, law_id=_identifier(law), descriptor_id=digest(descriptor))


def _history(root, step=None):
    if step is None:
        return digest(["ASC-ROOT-1", root["law_id"], root["descriptor_id"]])
    link = {k: v for k, v in step.items() if k not in ("law", "history_id")}
    return digest(["ASC-STEP-1", root["law_id"], root["descriptor_id"], link])


def _append(record, parent, observation):
    require(len(parent["coordinates"]) >= 2, "MINIMUM_PARENT_DIMENSION")
    require(type(observation) in (list, tuple) and len(observation) == 2
            and type(observation[0]) is str, "SINGLE_OBSERVATION")
    name, value = observation
    require(name in parent["coordinates"], "COORDINATE_MEMBERSHIP")
    encoded = word(value)
    child = condition_law(parent, name, value)
    previous = record["steps"][-1] if record["steps"] else record["root"]
    step = dict(_node(child), coordinate=name, value=encoded,
                parent_law_id=previous["law_id"], parent_descriptor_id=previous["descriptor_id"],
                prior_history_id=previous["history_id"])
    step["history_id"] = _history(record["root"], step)
    record["steps"].append(step)
    return child


def capture(root, observations, source):
    """Return untrusted candidate bytes. Never issue a trusted receipt here."""
    validate_source(source)
    require(type(root) is dict and "conditioning" in root and root["conditioning"] is None
            and type(root.get("coordinates")) is list and len(root["coordinates"]) == 3
            and type(root.get("scatter")) is list and "location" in root and "df" in root,
            "INVALID_ROOT")
    parent = make_law(root["coordinates"], root["location"], root["scatter"], root["df"])
    require(canonical(root) == canonical(parent), "INVALID_ROOT")
    require(type(observations) in (list, tuple) and len(observations) > 0, "SINGLE_OBSERVATION")
    require(len(observations) <= 2, "MINIMUM_PARENT_DIMENSION")
    first = _node(parent)
    first["history_id"] = _history(first)
    record = dict(schema=SCHEMA, root=first, source=source, steps=[])
    for item in observations:
        parent = _append(record, parent, item)
    proposed = canonical(record)
    decode(proposed)
    return proposed


def verify(raw, anchor, expected_source, descriptor):
    """Restore v1 only after independent mathematical replay and detached checks.

    This pure comparison does not authenticate the caller or issue execution
    credentials. Missing detached inputs cannot default to material in raw.
    """
    from tools.verify_r42_laws import verify_laws

    record = decode(raw)
    require(anchor is not None and expected_source is not None, "UNTRUSTED")
    validate_anchor(anchor)
    validate_source(expected_source)
    require(record["source"] == expected_source
            and digest(expected_source) == anchor["source_sha256"], "SOURCE_MISMATCH")
    laws = verify_laws(record)
    root = record["root"]
    require(anchor["root_law_id"] == root["law_id"]
            and anchor["root_descriptor_id"] == root["descriptor_id"], "ROOT_BINDING")
    previous = None
    schedule = []
    for node, law in zip([root, *record["steps"]], laws, strict=True):
        require(node["law_id"] == _identifier(node["law"]), "LAW_ID")
        require(node["descriptor_id"] == digest(law), "DESCRIPTOR_ID")
        if previous is not None:
            require(node["parent_law_id"] == previous["law_id"]
                    and node["parent_descriptor_id"] == previous["descriptor_id"], "PARENT_BINDING")
            require(node["prior_history_id"] == previous["history_id"], "PRIOR_HISTORY")
            schedule.append({k: node[k] for k in ("coordinate", "value")})
        require(node["history_id"] == _history(root, node if previous else None), "HISTORY_ID")
        previous = node
    require(anchor["observations"] == schedule, "SCHEDULE")
    require(canonical(descriptor) == canonical(laws[-1]), "TERMINAL_DESCRIPTOR")
    require(digest(record) == anchor["sidecar_sha256"], "SIDECAR_DIGEST")
    return laws[-1]


def extend(raw, descriptor, prefix_anchor, target_anchor, source, observation):
    """Append one preauthorized named observation to a verified 2-D prefix."""
    parent = verify(raw, prefix_anchor, source, descriptor)
    record = decode(raw)
    require(len(record["steps"]) == 1, "MINIMUM_PARENT_DIMENSION")
    validate_anchor(target_anchor)
    for field in ("root_law_id", "root_descriptor_id", "source_sha256"):
        require(prefix_anchor[field] == target_anchor[field], "CONFLICT")
    require(type(observation) in (list, tuple) and len(observation) == 2
            and type(observation[0]) is str, "SINGLE_OBSERVATION")
    next_item = {"coordinate": observation[0], "value": word(observation[1])}
    require(prefix_anchor["observations"] + [next_item] == target_anchor["observations"],
            "SCHEDULE")
    child = _append(record, parent, observation)
    proposal = canonical(record)
    return proposal, verify(proposal, target_anchor, source, child)
