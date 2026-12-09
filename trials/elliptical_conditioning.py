"""Generate one registered dimensionless elliptical shard and actually restore its Philox stream."""
import json
from pathlib import Path

import numpy as np

from asc.contracts import require
from asc.elliptical import condition_law, make_law, sample_from_uniforms, source_width, stream_descriptor
from asc.numerical_arrays import binding
from asc.registered_results import checked_json
from asc.statistical_arrays import statistical_array
from trials.statistical_foundations import _state

PATH = Path(__file__).with_name("elliptical_conditioning_v1.json")
DIGEST = "f8986cd0fc45fbc5d286cf3ee66b6e71822b41ab7d3bb45718ce99e408a4892b"


def run(operation):
    from tools.verify_elliptical_conditioning import verify

    spec = checked_json(PATH, 12277, DIGEST)
    require(operation in spec["operations"], "Unknown elliptical selector")
    reg = spec["operations"][operation]
    case = spec["cases"][reg["case"]]
    stream = spec["stream"]
    base = spec["base"]
    df = None if case["df"] is None else 6
    law=make_law(base["indices"],base["location"],base["scatter"],df)
    if case["dimension"]==2:
        law=condition_law(law,base["indices"][base["observed_index"]],base["observed_value"])
    mat,loc,cov,df=(law[k] for k in ("scatter","location","covariance","df"))
    require(binding([loc,mat,cov,df]) == binding([case[k] for k in ("location","scatter","covariance","df")]),
            "Computed law differs from preregistration")
    schedule=stream_descriptor(stream["root_seed"],reg["high_key"],stream["rows_per_shard"],stream["chunk_rows"],
                               stream["restart_after_rows"],source_width(law))
    require(schedule["words_per_row"]==case["consumed_per_row"],"Sampling word width")
    low,high=schedule["key_words"]
    rng=np.random.Generator(np.random.Philox(key=low|(high<<64),counter=schedule["counter"]))
    initial = _state(rng.bit_generator)
    n, split, words = schedule["row_count"], schedule["restart_after_rows"], schedule["words_per_row"]
    raw_a = rng.random((split, words))
    a = sample_from_uniforms(law,raw_a)
    checkpoint = _state(rng.bit_generator)
    saved = json.dumps(checkpoint)
    raw_b = rng.random((n-split, words))
    b = sample_from_uniforms(law,raw_b)
    final = _state(rng.bit_generator)
    restore = np.random.Generator(np.random.Philox(key=0))
    restore.bit_generator.state = json.loads(saved)
    raw_rep = restore.random((n-split,words))
    rep = sample_from_uniforms(law,raw_rep)
    restored_final = _state(restore.bit_generator)
    original_digest = binding([raw_b.tolist(), b.tolist()])
    restored_digest = binding([raw_rep.tolist(), rep.tolist()])
    equal = (raw_rep.tobytes() == raw_b.tobytes() and rep.tobytes() == b.tobytes()
             and final == restored_final and original_digest == restored_digest)
    require(equal, "Actual restored stream differs")
    raw, samples = np.vstack((raw_a,raw_b)), np.vstack((a,b))
    width = schedule["chunk_rows"]
    chunks = []
    for start in range(0,n,width):
        chunk = {"first_draw":reg["row_offset"]+start}
        for name, data in (("source_uniforms",raw),("samples",samples)):
            chunk[name] = statistical_array([width,data.shape[1]],["draw","variable"],
                                            data[start:start+width].ravel().tolist())
        chunks.append({**chunk,"sha256":binding(chunk)})
    result = {"schema":spec["result_schema"],"status":"PASS","operation":operation,
              "fixture_sha256":DIGEST,**reg,"df":df,"location":loc,"scatter":mat,"covariance":cov,
              "initial":initial,"checkpoint":checkpoint,"final":final,"restored_final":restored_final,
              "restart_verified":equal,"restart_suffix_sha256":original_digest,"restored_suffix_sha256":restored_digest,
              "chunks":chunks,"scope":spec["scope"],"empirical_validation":spec["empirical_validation"],
              "production_enabled":False}
    verify(result, operation)
    return result
