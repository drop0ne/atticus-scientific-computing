"""Replay fixed synthetic item scoring and a two-entity stochastic adapter from a verified stream."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asc.numerical_arrays import binding
from tools.numerical_cycle import git, read

FIXTURE = ROOT / "trials/synthetic_measurement_v1.json"
REGISTERED = "ce905dc3922d07e1e1d943122784cdd695f96b93b7bb4e7d2e6f7e43bc1c3cc0"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def score(row, scales):
    """Score the registered forward/reverse item pairs, returning centered scores, counts and missing reasons."""
    require(len(row) == 2*len(scales), "wrong number of responses")
    values, counts, missing = [], [], []
    for column, scale in enumerate(scales):
        lo, hi = scale["range"]
        answers = []
        for direction in range(2):
            item = 2*column + direction
            response = row[item]
            if response in ("PLANNED", "UNAVAILABLE"):
                missing.append([item, response])
            else:
                require(type(response) is int and lo <= response <= hi, "ordinal score domain")
                answers.append(lo+hi-response if direction else response)
        counts.append(len(answers))
        values.append(sum(answers)/len(answers) - scale["center"] if answers else None)
    return {"scores": values, "counts": counts, "missing": missing}


def measurement(spec):
    """Fit the leading population-covariance component from training rows and project held-out scores."""
    train = [score(row, spec["scales"]) for row in spec["train"]]
    held = [score(row, spec["scales"]) for row in spec["holdout"]]
    pairs = [row["scores"] for row in train]
    n = len(pairs)
    center = [sum(col)/n for col in zip(*pairs, strict=True)]
    centered = [(a-center[0], b-center[1]) for a, b in pairs]
    va = sum(a*a for a, b in centered)/n
    vb = sum(b*b for a, b in centered)/n
    cov = sum(a*b for a, b in centered)/n
    eigen = (va + vb + math.hypot(va-vb, 2*cov))/2
    # This positive, correlated two-column fixture identifies a unique leading direction.
    require(cov > 0 and eigen > va, "leading component identification")
    norm = math.hypot(cov, eigen-va)
    loading = [cov/norm, (eigen-va)/norm]
    projections = []
    for row in held:
        a, b = row["scores"]
        projections.append(None if a is None or b is None else (a-center[0])*loading[0] + (b-center[1])*loading[1])
    return {"train":train, "holdout":held, "center":center, "covariance":[[va,cov],[cov,vb]],
            "eigenvalue":eigen, "loading":loading, "heldout_projection":projections}


def verify_measurement(result, spec):
    """Check all observations against the registered rank-one latent construction and item masks."""
    eps = spec["absolute_tolerance"]
    train = spec["training_latent_reference"]
    require([x["scores"] for x in result["train"]] == [[z,2*z] for z in train], "training keys")
    require(all(x["counts"] == [2,2] and x["missing"] == [] for x in result["train"]), "training masks")
    held = result["holdout"]
    require([x["scores"] for x in held] == [[0,0],[1,2],[-1,-2],[2,None]], "held-out keyed score")
    require([x["counts"] for x in held] == [[2,2],[1,2],[1,1],[2,0]], "observed denominators")
    require([x["missing"] for x in held] == [[],[[1,"PLANNED"]],[[0,"UNAVAILABLE"],[3,"PLANNED"]],
                                               [[2,"PLANNED"],[3,"UNAVAILABLE"]]], "reason-coded masks")
    require(result["center"] == [0,0] and result["covariance"] == [[2.5,5.0],[5.0,10.0]]
            and result["eigenvalue"] == 12.5, "training-only covariance")
    require(all(abs(x - y/math.sqrt(5)) <= eps for x,y in zip(result["loading"], [1,2], strict=True)), "orientation")
    for actual,z in zip(result["heldout_projection"], spec["heldout_latent_reference"], strict=True):
        require(actual is None if z is None else abs(actual-z*math.sqrt(5)) <= eps, "held-out projection")


def advance(model, state, start, stop, uniforms):
    """Compute the registered synchronous event steps using an immutable indexed portion of the bound stream."""
    events = []
    layers = model["layers"]
    for tick in range(start, stop):
        previous = state.copy()
        state = []
        for i, entity in enumerate(model["entities"]):
            directed = sum(weight*value for weight, value in zip(layers["G"][i], previous, strict=True))
            numerator = (4+previous[i]+layers["T"][i]-layers["F"][i]+layers["V"][i]-layers["H"][i]
                         +model["contexts"][tick]+directed)
            require(0 <= numerator <= 10, "invalid probability")
            index = 2*tick+i
            active = uniforms[index] < numerator/10
            state.append(1 if active else -1)
            events.append({"tick":tick, "entity":entity, "draw_index":index, "active_tenths":numerator,
                           "state":state[-1]})
    return state, events


def adapter(spec, scores, uniforms):
    """Run, checkpoint and restart the four-tick binary toy model from two held-out scale scores."""
    require(len(uniforms) == 8 and all(type(x) is float and 0 <= x < 1 for x in uniforms), "uniform stream")
    model = spec["adapter"]
    initial = [int(scores["holdout"][i]["scores"][0]) for i in (1,2)]
    end, whole = advance(model, initial, 0, 4, uniforms)
    cut = model["checkpoint_after_ticks"]
    middle, prefix = advance(model, initial, 0, cut, uniforms)
    checkpoint = {"tick":cut, "next_draw":2*cut, "state":middle, "stream_sha256":binding(uniforms),
                  "model_sha256":binding(model)}
    restored = json.loads(json.dumps(checkpoint))
    require(restored["next_draw"] == 2*restored["tick"] and restored["stream_sha256"] == binding(uniforms)
            and restored["model_sha256"] == binding(model), "restart input binding")
    restarted, suffix = advance(model, restored["state"], restored["tick"], 4, uniforms)
    require(restarted == end and prefix + suffix == whole, "exact event restart")
    return {"initial":initial, "events":whole, "checkpoint":checkpoint, "final":end}


def verify_adapter(result, uniforms, spec):
    """Independently specialize the directed graph into two scalar recurrences and compare each ordered event."""
    state = [1,-1]
    require(result["initial"] == state and len(result["events"]) == 8, "initial or event count")
    for tick,context in enumerate([0,1,0,-1]):
        a,b = state
        numerators = [6+a+b+context,4+b+context]
        state = []
        for i,numerator in enumerate(numerators):
            index = 2*tick+i
            value = 1 if uniforms[index] < numerator/10 else -1
            expected = {"tick":tick, "entity":["unit_a","unit_b"][i], "draw_index":index,
                        "active_tenths":numerator, "state":value}
            require(binding(result["events"][index]) == binding(expected), "directed probabilities or event order")
            state.append(value)
        if tick == 1:
            checkpoint = {"tick":2,"next_draw":4,"state":state,"stream_sha256":binding(uniforms),
                          "model_sha256":binding(spec["adapter"])}
            require(binding(result["checkpoint"]) == binding(checkpoint), "restored checkpoint")
    require(result["final"] == state, "final state")


def calculate(path, revision):
    """Verify the native statistics envelope and compute the two successive, fixed synthetic slices."""
    from tools.run_native_science import verify as verify_native
    from tools.verify_statistical_foundations import verify as verify_statistics
    require(hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == REGISTERED, "registered measurement key")
    sources = ("tools/synthetic_measurement_trial.py", "trials/synthetic_measurement_v1.json")
    require(not git("status", "--porcelain", "--", *sources), "uncommitted measurement source")
    spec = read(FIXTURE)
    envelope = read(path)
    require(envelope.get("operation") == "statistics" and envelope.get("status") == "PASS", "statistics prerequisite")
    verify_native(envelope, revision)
    verify_statistics(envelope["result"])
    sampling = envelope["result"]["sampling"]
    first = sampling["chunks"][0]
    require(sampling["variables"] == ["X","Y"] and first["sha256"] == binding(first["samples"]), "sample binding")
    uniforms = first["samples"]["values"][:16:2]
    scores = measurement(spec)
    verify_measurement(scores, spec)
    simulation = adapter(spec, scores, uniforms)
    verify_adapter(simulation, uniforms, spec)
    return {"schema":"ASC-SYNTHETIC-SLICES-1", "source_revision":git("rev-parse", "HEAD"),
            "source_tree":git("rev-parse", "HEAD^{tree}"), "statistics_revision":revision,
            "derivation_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "fixture_sha256":REGISTERED,
            "statistics_receipt_sha256":hashlib.sha256(path.read_bytes()).hexdigest(), "chunk_sha256":first["sha256"],
            "uniforms":uniforms, "measurement":scores, "adapter":simulation, "empirical_validation":"NOT_RUN",
            "production_enabled":False, "scope":"FIXED_SYNTHETIC_ONLY"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run","verify"):
        sub = commands.add_parser(name)
        sub.add_argument("--statistics",type=Path,required=True)
        sub.add_argument("--revision",required=True)
        sub.add_argument("--output" if name == "run" else "--input",type=Path,required=True)
    args = parser.parse_args()
    calculated = calculate(args.statistics,args.revision)
    if args.command == "run":
        with args.output.open("x",encoding="utf-8") as dst:
            json.dump(calculated,dst,indent=2,sort_keys=True,allow_nan=False)
            dst.write("\n")
    else:
        require(binding(read(args.input)) == binding(calculated), "synthetic receipt differs")
    print(json.dumps({"status":"PASS","slices":["ordinal_scoring_rank_one","directed_binary_adapter"],
                      "revision":args.revision},sort_keys=True))
