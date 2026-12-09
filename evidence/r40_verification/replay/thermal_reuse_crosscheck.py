"""Read-only comparison of two independent sets of R38/R39 fixed thermal results."""
import argparse
import json
from pathlib import Path
import hashlib

def read(path):
    return json.loads(path.read_bytes())

def compare(actual_directory, prior_directory):
    old_ops=[f"nonsep_{study}_{i}" for study in ("space","time") for i in (1,2,3)]
    old_ops+=["unequal_equal_control",*(f"unequal_{study}_{i}" for study in ("space","time") for i in (1,2,3))]
    rows=[]
    for op in old_ops:
        left=read(prior_directory/(op+".json"));right=read(actual_directory/(op+".json"))
        a,b=left["result"],right["result"]
        assert a["operation"]==b["operation"]==op
        units={"temperature":1e-9,"interval_mean_temperature":1e-9,"interval_source_heat":2e-5,"contact_power_left_to_right":2e-7,"contact_temperature":1e-8,"contact_heat_left_to_right":2e-5}
        errors={}; counts={}
        for key,tol in units.items():
            aa,bb=a[key]["values"],b[key]["values"];counts[key]=len(aa)
            errors[key]=max(abs(x-y) for x,y in zip(aa,bb,strict=True));assert errors[key]<=tol
        rows.append({"selector":op,"values":sum(counts.values()),"max_errors":errors,
                     "canonical_result_digest_equal":left["result_sha256"]==right["result_sha256"]})
    return {"status":"PASS","scope":"Independent comparison of earlier actual numerical payloads to actual successor outputs",
            "original_producer":left["source"]["revision"],"successor_producer":right["source"]["revision"],
            "named_histories":len(rows),"identical_raw_result_digests":sum(r["canonical_result_digest_equal"] for r in rows),
            "quantities_compared":sum(r["values"] for r in rows),"details":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("actual",type=Path);p.add_argument("prior",type=Path);v=p.parse_args()
    print(json.dumps(compare(v.actual,v.prior),sort_keys=True,indent=2))
