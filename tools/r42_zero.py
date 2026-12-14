"""R42-Z01–Z04. Signed-zero controls on trusted, dimensionless static vectors.

At Y=±0 the innovation is −1. The X shift cancels 1/2 exactly, the
unscaled Schur diagonal is (3/4, 1), and the Student scale is (6+1)/7.
At Z=±0 the innovation vanishes, leaving Student scatter (3/4)(7/8).
All expected data, including detached digests, precede all producer calls.
"""
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import struct

from asc.conditional_provenance import capture, verify
from asc.elliptical import condition, condition_law, make_law


STATIC_PIN = "870aae7e6c042cf62efbd49e85da4e990eae9f90ba1038b33b9b91f8ad780c10"
SIGNS = {"+": 0.0, "-": -0.0}


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _hash(value):
    return sha256(_encode(value)).hexdigest()


def _word(x):
    return struct.pack(">d", x).hex()


def _matrix(rows, fn):
    return [[fn(x) for x in row] for row in rows]


def _check(expected, actual, field):
    if _encode(expected) != _encode(actual):
        raise ValueError(f"{field}: expected {expected!r}, observed {actual!r}")


def _descriptor(names, location, scatter, df, conditioning):
    # The root zero sign must survive the positive covariance multiplier.
    multiplier = 1.0 if df is None else float(Fraction(df, df - 2))

    def covariance(x):
        return x if x == 0 else float(Fraction(x) * Fraction(multiplier))

    return dict(schema="ASC-ELLIPTICAL-LAW-1", units="1", coordinates=list(names),
                family="GAUSSIAN" if df is None else "STUDENT_T", df=df,
                location=location, scatter=scatter, covariance=_matrix(scatter, covariance),
                marginals=["IDENTITY"] * len(names), conditioning=conditioning,
                scatter_convention="ELLIPTICAL_SCALE_MATRIX",
                covariance_convention="GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO")


def _register(source, variant):
    student = variant[0] == "T"
    s, y, z = map(SIGNS.get, variant[1:])
    root = _descriptor("XYZ", [.5, 1., s], [[1., .5, s], [.5, 1., 0.], [s, 0., 1.]],
                       6 if student else None, None)
    first = _descriptor("XZ", [0., 0.], [[.75, 0.], [0., 1.]], 7 if student else None,
                        dict(coordinate="Y", value=y, parent_df=root["df"]))
    last = _descriptor("X", [0.], [[21/32 if student else .75]], 8 if student else None,
                       dict(coordinate="Z", value=z, parent_df=first["df"]))
    _check([[.875 if student else .75]], last["covariance"], "known final covariance")
    nodes, observations = [], []
    for descriptor in (root, first, last):
        # Each retained name list is already sorted. Normalize only the ID projection.
        fields = {k: descriptor[k] for k in ("coordinates", "units", "family", "df")}

        def project(encode):
            return dict(fields, location=list(map(encode, descriptor["location"])),
                        scatter=_matrix(descriptor["scatter"], encode))

        normalized = project(lambda x: _word(0. if x == 0 else x))
        node = dict(law=project(_word), law_id=_hash(["ASC-LAW-1", normalized]),
                    descriptor_id=_hash(descriptor))
        if nodes:
            parent, obs = nodes[-1], descriptor["conditioning"]
            observation = dict(coordinate=obs["coordinate"], value=_word(obs["value"]))
            observations.append(observation)
            node.update(observation, parent_law_id=parent["law_id"],
                        parent_descriptor_id=parent["descriptor_id"], prior_history_id=parent["history_id"])
            link = {k: v for k, v in node.items() if k != "law"}
            node["history_id"] = _hash(["ASC-STEP-1", nodes[0]["law_id"], nodes[0]["descriptor_id"], link])
        else:
            node["history_id"] = _hash(["ASC-ROOT-1", node["law_id"], node["descriptor_id"]])
        nodes.append(node)
    wire = dict(schema="ASC-CONDITIONAL-PROVENANCE-DRAFT-1", source=source, root=nodes[0], steps=nodes[1:])
    anchor = dict(root_law_id=nodes[0]["law_id"], root_descriptor_id=nodes[0]["descriptor_id"],
                  observations=observations, source_sha256=_hash(source), sidecar_sha256=_hash(wire))
    return dict(descriptors=[root, first, last], wire=wire, anchor=anchor)


def _probe(name, targets, source, receipt):
    expected = targets[name]
    root, first, last = expected["descriptors"]
    actual = make_law(root["coordinates"], root["location"], root["scatter"], root["df"])
    _check(root, actual, "Z01 root")
    initial = actual
    observations = [("Y", SIGNS[name[2]]), ("Z", SIGNS[name[3]])]
    receipt.update(variant=name, expected=expected, indexed=[], named=[actual], substitutions={})
    for i, ((axis, value), target) in enumerate(zip(observations, (first, last), strict=True)):
        indexed = condition(actual["location"], actual["scatter"], actual["df"], 1, value)
        actual = condition_law(actual, axis, value)
        receipt["indexed"].append(indexed)
        receipt["named"].append(actual)
        wanted = {k: target[k] for k in ("location", "scatter", "covariance", "df")}
        wanted.update(remaining=[0] if i else [0, 2], schur=[[.75]] if i else [[.75, 0.], [0., 1.]])
        _check(wanted, indexed, f"Z0{i+2} indexed")
        _check(target, actual, f"Z0{i+2} named")
    raw = capture(initial, observations, source)
    receipt["observed_wire_sha256"] = sha256(raw).hexdigest()
    if raw != _encode(expected["wire"]):
        raise ValueError("Z04 static sidecar bytes")
    _check(last, verify(raw, expected["anchor"], source, actual), "Z04 restoration")
    for pos, guard in enumerate(("ROOT_BINDING", "SCHEDULE", "SCHEDULE"), 1):
        other = name[:pos] + ("-" if name[pos] == "+" else "+") + name[pos+1:]
        alternate = targets[other]
        for node, replacement in zip([expected["wire"]["root"], *expected["wire"]["steps"]],
                                     [alternate["wire"]["root"], *alternate["wire"]["steps"]], strict=True):
            _check(node["law_id"], replacement["law_id"], "zero-normalized law")
        try:
            verify(raw, alternate["anchor"], source, actual)
        except ValueError as exc:
            observed = str(exc)
        else:
            observed = "ACCEPT"
        receipt["substitutions"][other] = dict(expected=guard, observed=observed)
        _check(guard, observed, "Z04 alternate detached binding")


def run():
    """Return static-vector evidence only. Does not authorize a captured source."""
    path = Path(__file__).resolve().parents[1] / "research/r42_a01/examples.json"
    data = path.read_bytes()
    _check(STATIC_PIN, sha256(data).hexdigest(), "A01 examples")
    source = json.loads(data)["G-DYADIC/YZ"]["sidecar"]["source"]
    _check("STATIC_VECTOR", source["role"], "source role")
    targets = {"".join(k): _register(source, "".join(k)) for k in product("GT", "+-", "+-", "+-")}
    report = dict(status="PASS", static_pin=STATIC_PIN, expected_sha256=_hash(targets), cases={})
    for name in targets:
        receipt = report["cases"][name] = {"disposition": "PASS"}
        try:
            _probe(name, targets, source, receipt)
        except Exception as exc:
            report["status"] = receipt["disposition"] = "FAIL"
            receipt["failure"] = f"{type(exc).__name__}: {exc}"
    _check(report["expected_sha256"], _hash(targets), "unchanged static targets")
    return report
