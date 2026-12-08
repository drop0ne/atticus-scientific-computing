"""Scalar verification of all original uniform draws, transformed pairs and copula family bounds."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from asc.contracts import unique_object
from asc.numerical_arrays import binding
from asc.statistical_arrays import unpack_statistical
from tools.verify_statistical_foundations import _philox_state, philox_block, require

FIXTURE = ROOT/"trials/gaussian_copula_v1.json"
REGISTERED = "2d7fd3e687f81dbe25d0abd77e0ec9a14d8164f85c7eb9587feb914534ebd968"
CASES = ("copula_negative", "copula_independent", "copula_positive")
RESULT_KEYS = {"schema", "status", "operation", "fixture_sha256", "scope", "empirical_validation",
               "production_enabled", "rho", "spawn_path", "stream", "source_ids", "variable_ids",
               "initial", "checkpoint", "final", "chunks", "restart_suffix_sha256", "observed"}


def _replay_pairs(report, spec, case):
    """Rebuild Philox words and both marginal samples using scalar polar normals and erfc."""
    stream = spec["stream"]
    count, width, split = stream["sample_pairs"], stream["chunk_pairs"], stream["restart_after_pairs"]
    low, high = stream["root_seed"], case["spawn_path"][0]
    for name, n in (("initial",0),("checkpoint",split),("final",count)):
        require(binding(report[name]) == binding(_philox_state(n, low, high)), "Philox "+name)
    words = [word for counter in range(1, count//2+1) for word in philox_block(counter,low,high)]
    require(type(report["chunks"]) is list and len(report["chunks"]) == count//width, "complete copula chunks")
    source, values = [], []
    tol = spec["tolerances"]
    rho = case["rho"]
    for index, chunk in enumerate(report["chunks"]):
        require(type(chunk) is dict and set(chunk) == {"first_draw", "source_uniforms", "marginals", "sha256"}
                and type(chunk["first_draw"]) is int and chunk["first_draw"] == index*width, "chunk ordering")
        require(chunk["sha256"] == binding({k: v for k, v in chunk.items() if k != "sha256"}), "chunk digest")
        raw_shape, raw = unpack_statistical(chunk["source_uniforms"], ["draw","variable"])
        shape, samples = unpack_statistical(chunk["marginals"], ["draw","variable"])
        require(raw_shape == shape == [width,2], "copula chunk shape")
        for j in range(0, 2*width, 2):
            at = 2*index*width+j
            uv = [math.ldexp(float(w >> 11), -53) for w in words[at:at+2]]
            require(raw[j:j+2] == uv, "raw copula draw diverges from Philox words")
            u,v = uv
            radius = math.sqrt(-2*math.log1p(-u))
            a = radius*math.cos(math.tau*v)
            b = rho*a + math.sqrt((1-rho)*(1+rho))*radius*math.sin(math.tau*v)
            # Separate scalar special functions from SciPy's ndtr and log_ndtr.
            expected = [2*math.erfc(-a/math.sqrt(2))-2, -math.log(0.5*math.erfc(b/math.sqrt(2)))]
            xy = samples[j:j+2]
            require(all(math.isclose(x, y, abs_tol=tol["transformed_absolute"],
                    rel_tol=tol["transformed_relative"]) for x,y in zip(xy,expected,strict=True)),
                    "draw-by-draw Gaussian copula transform")
            require(-2 <= xy[0] <= 2 and xy[1] >= 0, "marginal support")
            source.append(uv)
            values.append(xy)
    require(report["restart_suffix_sha256"] == binding([source[split:],values[split:]]),
            "raw and transformed restart suffix")
    return values


def _marginal_gap(cdfs):
    n = len(cdfs)
    return max(max(abs(p-i/n),abs(p-(i+1)/n)) for i,p in enumerate(sorted(cdfs)))


def _joint_checks(values, record, spec, rho):
    """Independently check joint probability, disjoint concordance and both full CDFs."""
    n = len(values)
    cdfs_x = [(x+2)/4 for x,_ in values]
    cdfs_y = [-math.expm1(-y) for _,y in values]
    gaps = [_marginal_gap(cdfs_x),_marginal_gap(cdfs_y)]
    quadrant = sum(x <= 0 and y <= math.log(2) for x,y in values)
    concordant = 0
    for (ax,ay),(bx,by) in zip(values[::2],values[1::2],strict=True):
        require(ax != bx and ay != by, "tie in disjoint pair")
        concordant += (ax < bx) == (ay < by)
    require(type(record) is dict and set(record) == {"marginal_dkw","quadrant_count","concordant_count"}
            and type(record["quadrant_count"]) is int and record["quadrant_count"] == quadrant
            and type(record["concordant_count"]) is int and record["concordant_count"] == concordant,
            "observed joint counts")
    require(type(record["marginal_dkw"]) is list and len(record["marginal_dkw"]) == 2
            and all(type(obs) is float and abs(obs-expected) <= spec["tolerances"]["reported_probability"]
                    for obs,expected in zip(record["marginal_dkw"],gaps)), "observed marginal CDFs")
    # Rotational symmetry gives a same-sign wedge of angle pi-acos(rho) in each half-plane.
    concordance_ref = 1-math.acos(rho)/math.pi
    quadrant_ref = concordance_ref/2
    budget = spec["joint_budget"]
    log_term = math.log(2*budget["comparisons"]/budget["family_alpha"])
    eps_n, eps_pairs = math.sqrt(log_term/(2*n)), math.sqrt(log_term/n)
    require(max(gaps) <= eps_n and abs(quadrant/n - quadrant_ref) <= eps_n
            and abs(concordant/(n//2) - concordance_ref) <= eps_pairs, "copula joint acceptance family")
    return {"marginal_dkw":gaps, "quadrant_probability":quadrant/n, "quadrant_reference":quadrant_ref,
            "concordance_probability":concordant/(n//2), "concordance_reference":concordance_ref,
            "kendall_tau_reference":2*concordance_ref-1, "marginal_and_quadrant_limit":eps_n,
            "disjoint_concordance_limit":eps_pairs}


def verify(report, operation=None):
    """Validate one payload under its fixed selector, independent stream identity and joint budget."""
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == REGISTERED, "copula registration")
    spec = json.loads(raw)
    require(type(report) is dict and set(report) == RESULT_KEYS, "copula result schema")
    op = report["operation"]
    require(type(op) is str and op in spec["operations"] and (operation is None or operation == op),
            "fixed copula selector")
    case = spec["operations"][op]
    require(report["schema"] == "ASC-GAUSSIAN-COPULA-RESULT-1" and report["status"] == "PASS"
            and report["fixture_sha256"] == REGISTERED and report["scope"] == spec["scope"]
            and report["empirical_validation"] == spec["empirical_validation"] and report["production_enabled"] is False
            and binding(report["rho"]) == binding(case["rho"]) and binding(report["spawn_path"]) == binding(case["spawn_path"])
            and binding(report["stream"]) == binding(spec["stream"]) and report["source_ids"] == ["U","V"]
            and report["variable_ids"] == ["X","Y"], "copula stream, sign, labels or hold")
    size = len(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii"))
    require(size <= spec["max_compact_result_bytes"], "copula result exceeds registration")
    values = _replay_pairs(report,spec,case)
    checks = _joint_checks(values,report["observed"],spec,case["rho"])
    return {"status":"PASS", "operation":op, "rho":case["rho"], "sample_pairs":len(values),
            "result_bytes":size, **checks}


def verify_study(results):
    """Check all three required cases in the preregistered twelve-comparison family."""
    require(type(results) is dict and set(results) == set(CASES), "incomplete copula family")
    return {"status":"PASS", "family_alpha":0.01, "comparisons":12,
            "cases":{op:verify(results[op],op) for op in CASES}, "empirical_validation":"NOT_APPLICABLE"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload",type=Path)
    args = parser.parse_args()
    with args.payload.open("rb") as stream:
        data = stream.read(60001)
    require(len(data) <= 60000, "bounded copula payload")
    print(json.dumps(verify(json.loads(data,object_pairs_hook=unique_object)),sort_keys=True))
