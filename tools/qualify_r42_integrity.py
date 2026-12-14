"""P01–P09 and S02–S03 on the four hash-pinned static synthetic controls.

Static vectors exercise the wire, transition and detached-binding guards only.
The calling gate records its own measured execution source and runtime. The
independent math verifier supplies expected v1 bytes. All mutations run against
the original detached control except explicit changes to the trust input.
"""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from asc.conditional_provenance import capture, verify
from asc.conditional_wire import canonical, decode, digest, real, word
from asc.elliptical import condition_law, make_law
from tools.verify_r42_laws import verify_laws

ROOT = Path(__file__).resolve().parents[1]
STATIC = "870aae7e6c042cf62efbd49e85da4e990eae9f90ba1038b33b9b91f8ad780c10"
TRIAL = "f8986cd0fc45fbc5d286cf3ee66b6e71822b41ab7d3bb45718ce99e408a4892b"
MANIFEST = "81395a5f1ec7c8d2eef38e1e7f0d4591d355c324635a1521db6fb271870eb1a9"
EXAMPLE = "ed2497efb9efcccbc1be4b3c9255c317440efcec53a6f81a0e61680b26e5759c"
# Expanded before execution from the frozen trial cases and v1 conventions.
LEGACY = {
    "g3": "2ae21f4ca44fb91ca9b96eccc470b907ac88c622e5327072d50d079bfb26936a",
    "g_cond": "6750802908233e9770d70f4ec0ed6fcd19c7ec1043a271da8544fcc2d2776e8c",
    "t6": "c5d03c1961aa6c54f8f34af677a99dae7b0d9bb629f6cb4428ba1e2fd3a50339",
    "t_cond": "7c73449af7f0567d8a8e4496aab12ad6d9e1a887a6047704c152b914d8c8b55d",
}


def _check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def _load(path, expected):
    data = (ROOT / path).read_bytes()
    _check(sha256(data).hexdigest() == expected, str(path))
    return json.loads(data)


def _refusal(target, operation):
    try:
        operation()
    except ValueError as exc:
        _check(str(exc) == target, f"Expected {target}, received {exc}")
        return str(exc)
    raise AssertionError(f"Missing rejection at {target}")


def _flip(data):
    return ("1" if data[0] == "0" else "0") + data[1:]


def _rehash(record, step):
    link = {k: v for k, v in step.items() if k not in ("law", "history_id")}
    root = record["root"]
    step["history_id"] = digest(["ASC-STEP-1", root["law_id"], root["descriptor_id"], link])


def _rebind_gaussian(record, descriptors):
    """Rehash intentionally inconsistent, positive-zero, sorted Gaussian nodes."""
    parent = record["root"]
    for step, descriptor in zip(record["steps"], descriptors[1:], strict=True):
        _check(step["law"]["coordinates"] == sorted(step["law"]["coordinates"])
               and step["law"]["family"] == "GAUSSIAN", "P05 domain")
        step.update(law_id=digest(["ASC-LAW-1", step["law"]]), descriptor_id=digest(descriptor),
                    parent_law_id=parent["law_id"], parent_descriptor_id=parent["descriptor_id"],
                    prior_history_id=parent["history_id"])
        _rehash(record, step)
        parent = step


def _wire_controls(record):
    raw = canonical(record)
    yield "duplicate JSON key", b'{"root":{},' + raw[1:], "Duplicate JSON field"
    yield "trailing LF", raw + b"\n", "Noncanonical sidecar bytes"
    yield "unsorted member names", b'{"steps":' + canonical(record["steps"]) + b',' + canonical(
        {k: v for k, v in record.items() if k != "steps"})[1:], "Noncanonical sidecar bytes"
    yield "unknown schema", canonical(dict(record, schema="v0")), "Unsupported sidecar schema"
    yield "extra member", canonical(dict(record, extra=None)), "Invalid sidecar fields"
    altered = deepcopy(record)
    del altered["steps"][0]["parent_law_id"]
    yield "missing parent_law_id", canonical(altered), "Invalid step fields"
    altered = deepcopy(record)
    altered["root"]["law_id"] = "f"*63
    yield "wrong digest length", canonical(altered), "Invalid lowercase hex law_id"
    for value, guard in (("3FF0000000000000", "Invalid lowercase hex binary64 word"),
                         ("3ff000000000000", "Invalid lowercase hex binary64 word"),
                         ("7ff8000000000000", "Nonfinite binary64 word"),
                         ("7ff0000000000000", "Nonfinite binary64 word")):
        altered = deepcopy(record)
        altered["steps"][0]["value"] = value
        yield "observation word " + value, canonical(altered), guard
    altered = deepcopy(record)
    altered["root"]["law"]["units"] = "m"
    yield "units m", canonical(altered), "Expected dimensionless units"
    altered = deepcopy(record)
    altered["root"]["law"]["scatter"][0].pop()
    yield "matrix dimension", canonical(altered), "Invalid scatter shape"
    yield "oversize", raw.ljust(16385), "Invalid sidecar byte length"
    yield "depth nine", b"["*9 + b"]"*9, "Sidecar nesting limit exceeded"
    yield "floating token", raw.replace(b'"df":null', b'"df":0.0', 1), "Unsupported JSON number"
    yield "nested duplicate", raw.replace(b'"df":null', b'"df":null,"df":null', 1), "Duplicate JSON field"


def _compatibility():
    spec = _load("trials/elliptical_conditioning_v1.json", TRIAL)
    folder = Path("evidence/reusable_components_001")
    archive = _load(folder / "manifest.json", MANIFEST)
    base = spec["base"]
    result = {}
    for name, stored_hash in LEGACY.items():
        case = spec["cases"][name]
        parent_df = 6 if name.startswith("t") else None
        parent = make_law(base["indices"], base["location"], base["scatter"], parent_df)
        expected = {k: case[k] for k in ("location", "df", "scatter", "covariance")}
        evidence = {}
        for shard in range(8):
            file = f"elliptic_{name}_{shard}.json"
            evidence[file] = archive["captures"][file]["sha256"]
            original = _load(folder / file, evidence[file])["result"]
            _check(original["fixture_sha256"] == TRIAL and original["case"] == name
                   and original["shard_index"] == shard and
                   canonical({k: original[k] for k in expected}) == canonical(expected), file)
        child = name.endswith("_cond")
        actual = condition_law(parent, "X2", 2.) if child else parent
        expected.update(schema="ASC-ELLIPTICAL-LAW-1", units="1",
                        coordinates=["X1", "X3"] if child else base["indices"],
                        family="GAUSSIAN" if parent_df is None else "STUDENT_T",
                        marginals=["IDENTITY"]*case["dimension"],
                        scatter_convention="ELLIPTICAL_SCALE_MATRIX",
                        covariance_convention="GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
                        conditioning=dict(coordinate="X2", value=2., parent_df=parent_df) if child else None)
        _check(digest(expected) == stored_hash and canonical(actual) == canonical(expected), name)
        result[name] = dict(expected=stored_hash, observed=digest(actual), captures=evidence)
    original = _load("evidence/r40_verification/component_examples.json", EXAMPLE)["named_conditional"]
    # Explicit input of docs/INTERNAL_SCIENTIFIC_COMPONENTS.md.
    parent = make_law(["x", "y", "z"], [0.]*3, [[1., .5, 0.], [.5, 1., .25], [0., .25, 1.]])
    _check(canonical(condition_law(parent, "x", 2.)) == canonical(original), "R40 named example")
    return dict(case_id="S03", descriptors=result, fixture=TRIAL, manifest=MANIFEST,
                original_example=EXAMPLE, example_descriptor=digest(original), disposition="PASS")


def run():
    """Exercise the registered integrity guards. Any missed or wrong guard fails."""
    examples = _load("research/r42_a01/examples.json", STATIC)
    base = examples["G-DYADIC/YZ"]
    record, anchor = base["sidecar"], base["anchor"]
    source = record["source"]
    _check(source["role"] == "STATIC_VECTOR", "P01 source")
    controls = {}
    for name, item in examples.items():
        raw = canonical(item["sidecar"])
        laws = verify_laws(item["sidecar"])
        observed = [(x["coordinate"], real(x["value"])) for x in item["anchor"]["observations"]]
        _check(capture(laws[0], observed, source) == raw, "P01 " + name)
        restored = verify(raw, item["anchor"], source, laws[-1])
        _check(canonical(restored) == canonical(laws[-1]), "P01 terminal")
        last = item["sidecar"]["steps"][-1]
        controls[name] = dict(expected=item["anchor"]["sidecar_sha256"], observed=digest(item["sidecar"]),
                              anchor_sha256=digest(item["anchor"]), law=last["law_id"],
                              descriptor=last["descriptor_id"], history=last["history_id"])
    for family in ("G-DYADIC", "T-DYADIC"):
        left, right = (controls[family + "/" + order] for order in ("YZ", "ZY"))
        _check(left["law"] == right["law"] and all(left[k] != right[k]
               for k in ("descriptor", "history", "observed")), "P01 ordering")
    laws = verify_laws(record)
    alternate = examples["G-DYADIC/ZY"]["sidecar"]
    rows = []

    def reject(case, label, data, guard, *, trust=anchor, terminal=laws[-1], isolated=None, witness=None):
        raw = data if type(data) is bytes else canonical(data)
        if isolated:
            _refusal(guard, isolated)
        observed = _refusal(guard, lambda: verify(raw, trust, source, terminal))
        rows.append(dict(case_id=case, variant=label, input_sha256=sha256(raw).hexdigest(),
                         anchor_sha256=None if trust is None else digest(trust),
                         requested_order="YZ", terminal_sha256=digest(terminal),
                         target_guard=guard, expected="REFUSE", observed=observed,
                         witness_or_first_difference=witness or label, disposition="PASS"))

    for case in ("P02", "P09"):
        root = deepcopy(laws[0])
        if case == "P02":
            root["location"][0] = -0.
        else:
            root["location"][1] = -1.
            for key in ("scatter", "covariance"):
                matrix = root[key]
                matrix[1][1], matrix[0][1], matrix[1][0] = 4., 1., 1.
        changed = decode(capture(root, [("Y", 1.), ("Z", -1.)], source))
        _check(canonical(verify_laws(changed)) == canonical([root, *laws[1:]]), case + " laws")
        old, new = record["root"], changed["root"]
        _check((old["law_id"] == new["law_id"]) == (case == "P02") and
               old["descriptor_id"] != new["descriptor_id"] and
               old["history_id"] != new["history_id"] and digest(changed) != digest(record), case)
        for a, b in zip(record["steps"], changed["steps"], strict=True):
            _check(a["law_id"] == b["law_id"] and a["descriptor_id"] == b["descriptor_id"]
                   and a["history_id"] != b["history_id"], case + " descendant")
        reject(case, "signed zero" if case == "P02" else "distinct positive definite parent",
               changed, "ROOT_BINDING", witness={"root": new, "histories": [
                   step["history_id"] for step in changed["steps"]]})

    for field, original in (("parent_law_id", "law_id"), ("parent_descriptor_id", "descriptor_id"),
                            ("prior_history_id", "history_id")):
        altered = deepcopy(record)
        step = altered["steps"][1]
        step[field] = record["root"][original]
        _rehash(altered, step)
        _check(step[field] != record["steps"][0][original] and verify_laws(altered) == laws, field)
        reject("P03", field, altered, "PRIOR_HISTORY" if field == "prior_history_id" else "PARENT_BINDING")
    altered = deepcopy(record)
    altered["steps"][0] = alternate["steps"][0]
    step = altered["steps"][1]
    first = altered["steps"][0]
    step.update(parent_law_id=first["law_id"], parent_descriptor_id=first["descriptor_id"],
                prior_history_id=first["history_id"])
    _rehash(altered, step)
    reject("P03", "splice Z first", altered, "COORDINATE_MEMBERSHIP", isolated=lambda: verify_laws(altered))

    first, last = record["steps"]
    swapped = canonical(dict(record, steps=[last, first]))
    reject("P04", "swap", swapped, "Invalid coordinate dimension", isolated=lambda: decode(swapped))
    prefix = dict(record, steps=[first])
    prefix_anchor = dict(anchor, observations=anchor["observations"][:1], sidecar_sha256=digest(prefix))
    _check(verify(canonical(prefix), prefix_anchor, source, laws[1]) == laws[1], "P04 valid prefix")
    reject("P04", "truncate", prefix, "SCHEDULE", terminal=laws[1])
    extra = canonical(dict(record, steps=[first, last, last]))
    reject("P04", "duplicate", extra, "Invalid sidecar step count", isolated=lambda: decode(extra))
    reject("P04", "whole alternate path", alternate, "SCHEDULE", terminal=verify_laws(alternate)[-1])

    for field in ("observation", "location", "scatter"):
        altered, descendants = deepcopy(record), deepcopy(laws)
        first, last = altered["steps"]
        if field == "observation":
            first["value"] = word(-1.)
            descendants[1]["conditioning"]["value"] = -1.
        elif field == "location":
            last["law"]["location"] = [word(1.)]
            descendants[-1]["location"] = [1.]
        else:
            last["law"]["scatter"] = [[word(1.)]]
            descendants[-1].update(scatter=[[1.]], covariance=[[1.]])
        _rebind_gaussian(altered, descendants)
        guard = "TRANSITION_SCATTER" if field == "scatter" else "TRANSITION_LOCATION"
        reject("P05", field, altered, guard, terminal=descendants[-1], isolated=lambda: verify_laws(altered))

    for field in ("root_law_id", "root_descriptor_id"):
        reject("P06", field, record, "ROOT_BINDING", trust={**anchor, field: _flip(anchor[field])})
    embedded = canonical(dict(record, anchor=anchor))
    reject("P06", "embedded trust", embedded, "Invalid sidecar fields", trust=None,
           isolated=lambda: decode(embedded))
    reject("P06", "missing anchor", record, "UNTRUSTED", trust=None)
    for field in ("revision", "tree", "closure_sha256", "runtime_fingerprint", "role"):
        altered = deepcopy(record)
        altered["source"][field] = "CAPTURED" if field == "role" else _flip(source[field])
        _check(digest(altered["source"]) != anchor["source_sha256"] and verify_laws(altered) == laws, field)
        reject("P08" if field == "role" else "P07", field, altered, "SOURCE_MISMATCH")

    for variant, raw, guard in _wire_controls(record):
        reject("S02", variant, raw, guard, isolated=lambda: decode(raw))
    compatibility = _compatibility()
    legacy = condition_law(laws[1], "Z", -1.)
    _check(canonical(legacy) == canonical(laws[-1]), "legacy child")
    compatibility["unbound_terminal_sha256"] = digest(legacy)
    compatibility["legacy_as_root"] = _refusal("INVALID_ROOT", lambda: capture(legacy, [("X", 1.)], source))
    compatibility["legacy_as_sidecar"] = _refusal(
        "Unsupported JSON number", lambda: verify(canonical(legacy), None, source, legacy))
    return dict(status="PASS", static_pin=STATIC, source=source,
                P01=controls, mutations=rows, S03=compatibility)
