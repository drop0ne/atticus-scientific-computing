"""Carry ten verified t6 rows into the pinned R37 synthetic scoring and event laws."""
import json
import math
from pathlib import Path

from asc.contracts import require
from asc.numerical_arrays import binding
from asc.registered_results import checked_json
from tools.synthetic_measurement_trial import advance, score

ROOT = Path(__file__).resolve().parents[1]


def evaluate(shard):
    """Bind all item responses, scores, event draws, checkpoint and replay to one verified shard."""
    from tools.verify_elliptical_conditioning import _cdf, _rows, _spec

    spec = _spec()
    rows = _rows(shard, "elliptic_t6_0", spec)[:10]

    bridge = spec["adapter"]
    r37 = checked_json(ROOT/bridge["fixture"], 2458, bridge["sha256"])
    require(len(rows) == 10 and shard["operation"] == "elliptic_t6_0", "Unbound elliptical bridge")
    p = [[_cdf(x,6) for x in row[:2]] for row in rows]
    ordinals,scores = [],[]
    for p0,p1 in p[:2]:
        guard=spec["tolerances"]["threshold_guard_probability"]
        require(all(all(abs(prob-k/m)>guard for k in range(m+1)) for prob,m in ((p0,5),(p1,9))),
                "Ambiguous ordinal category")
        k1,k2=1+math.floor(5*p0),1+math.floor(9*p1)
        items=[k1,6-k1,k2,10-k2]
        row=score(items,r37["scales"])
        require(row=={"scores":[float(k1-3),float(k2-5)],"counts":[2,2],"missing":[]},
                "Ordinal scoring differs from pinned forward/reverse keys")
        scores.append(row)
        ordinals.append(items)
    uniforms=[it[0] for it in p[2:10]]
    model=r37["adapter"]
    initial=[-1 if row["scores"][0]<0 else 1 for row in scores]
    final, events=advance(model,initial,0,4,uniforms)
    mid, prefix=advance(model,initial,0,2,uniforms)
    checkpoint={"state":mid,"tick":2,"next_draw":4,"stream_sha256":binding(uniforms),"model_sha256":binding(model)}
    saved=json.loads(json.dumps(checkpoint))
    end, suffix=advance(model,saved["state"],saved["tick"],4,uniforms)
    require(events==prefix+suffix and final==end, "Synthetic event restart")
    state=initial.copy()
    for tick,context in enumerate((0,1,0,-1)):
        a,b=state
        probabilities=(6+a+b+context,4+b+context)
        state=[]
        for i,num in enumerate(probabilities):
            draw=2*tick+i
            require(abs(uniforms[draw]-num/10)>spec["tolerances"]["threshold_guard_probability"],
                    "Ambiguous adapter draw")
            chosen=1 if uniforms[draw]<num/10 else -1
            require(events[draw]=={"tick":tick,"entity":("unit_a","unit_b")[i],"draw_index":draw,
                                  "active_tenths":num,"state":chosen},"Independent event replay")
            state.append(chosen)
        if tick==1:
            require(state==mid,"Independent state checkpoint")
    require(state==final,"Independent final state")
    return {"id":bridge["id"],"status":"PASS","operation":shard["operation"],"shard_sha256":binding(shard),
            "historical_fixture_sha256":bridge["sha256"],"row_indices":list(range(10)),"ordinal_pits":p[:2],
            "items":ordinals,"scores":scores,"event_uniforms":uniforms,"initial":initial,"final":final,
            "events":events,"checkpoint":checkpoint,"restart_verified":True,
            "population":bridge["population"],"evidence_class":bridge["evidence_class"],"law_class":bridge["law_class"]}
