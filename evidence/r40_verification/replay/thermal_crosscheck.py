"""Second, read-only replay of measured three-layer thermal fields, fluxes, sources and cancellation."""
import argparse
import hashlib
import json
import math
from pathlib import Path

def read(path): return json.loads(path.read_bytes())
def ident(raw): return hashlib.sha256(raw).hexdigest()
def canon(obj): return json.dumps(obj, separators=(",",":"), sort_keys=True, allow_nan=False).encode("ascii")
def error(a,b): return max(abs(i-j) for i,j in zip(a,b,strict=True))

def law(d):
    x=d["geometry"]["faces_m"]; area=d["geometry"]["area_m2"]
    regions=d["regions"]; a_r=sum((r["right_m"]-r["left_m"])/r["k_W_m_K"] for r in regions)
    centers=[(a+b)/2 for a,b in zip(x,x[1:])]
    ri=[next(i for i,r in enumerate(regions) if r["left_m"]<=u<r["right_m"]) for u in centers]
    rc=[sum(max(0.,min(u,r["right_m"])-r["left_m"])/r["k_W_m_K"] for r in regions)/a_r for u in centers]
    k=[regions[i]["k_W_m_K"] for i in ri];c=[regions[i]["C_J_m3_K"] for i in ri]
    w=[b-a for a,b in zip(x,x[1:])]
    half=[dw/(2*area*ck) for dw,ck in zip(w,k,strict=True)]
    resist=[half[0],*(a+b for a,b in zip(half,half[1:])),half[-1]]
    left=d["boundaries"]["left"]["temperature_K"]; right=d["boundaries"]["right"]["temperature_K"]
    phi=d["physics"]
    amplitude=[phi["amplitude_K"]*math.sin(math.pi*s) for s in rc];gamma=phi["decay_rate_per_s"]
    mass=[area*dw*ck for dw,ck in zip(w,c,strict=True)]
    watts=[a*area*dw*(math.pi**2/(ck*a_r*a_r)-gamma*cp)
           for a,dw,ck,cp in zip(amplitude,w,k,c,strict=True)]
    initial=[left+(right-left)*s + a for s,a in zip(rc,amplitude,strict=True)]
    def powers(field):
        full=[left,*field,right]
        return [(a-b)/res for a,b,res in zip(full[:-1],full[1:],resist,strict=True)]
    return initial,watts,mass,gamma,powers

def geometric_trapezoid(start,stop,dt,gamma):
    n=round((stop-start)/dt)
    return dt/2*math.exp(-gamma*start)*(1+math.exp(-gamma*dt))*math.expm1(-gamma*n*dt)/math.expm1(-gamma*dt)

def review(caps,repo):
    fixture=repo/"trials/layered_transient_v1.json"
    assert ident(fixture.read_bytes())=="dafb8abfc4933b43fb1056ed79893223d57089149c5e25b6aeceec77435256bb"
    spec=read(fixture); limits=spec["limits"]; groups={}; revisions=set()
    for op,d in spec["operations"].items():
        capture=read(caps/(op+".json"));r=capture["result"];revisions.add(capture["source"]["revision"])
        assert r["operation"]==op and capture["result_sha256"]==ident(canon(r))
        initial,watts,mass,gamma,powers=law(d);n=len(initial)
        f=r["temperature"]["values"];p=r["face_power"]["values"];h=r["cumulative_face_heat"]["values"]
        q=r["interval_source_heat"]["values"];m=r["interval_mean_temperature"]["values"]
        times=d["schedule"]["observations_s"];dt=times[-1]/d["schedule"]["steps"]
        e0=error(f[:n],initial);ep=eq=eh=eb=0.
        for i,t in enumerate(times):
            ep=max(ep,error(p[i*(n+1):(i+1)*(n+1)],powers(f[i*n:(i+1)*n])))
            if i:
                j=i-1
                dur=t-times[j];w=geometric_trapezoid(times[j],t,dt,gamma)
                eq=max(eq,error(q[j*n:i*n],[v*w for v in watts]))
                dh=[a-b for a,b in zip(h[i*(n+1):(i+1)*(n+1)],h[j*(n+1):i*(n+1)],strict=True)]
                eh=max(eh,error(dh,[v*dur for v in powers(m[j*n:i*n])]))
                residual=[mass[k]*(f[i*n+k]-f[j*n+k])-q[j*n+k]-dh[k]+dh[k+1] for k in range(n)]
                eb=max(eb,max(map(abs,residual)))
        assert e0<=limits["initial_K"] and ep<=limits["power_W"] and eq<=limits["heat_J"] and eh<=limits["heat_J"] and eb<=limits["cell_balance_J"]
        groups[op]={"initial_cells":n,"face_power_values":len(p),"source_intervals":len(q),
                    "max_initial_K":e0,"max_face_W":ep,"max_source_J":eq,"max_face_heat_J":eh,
                    "max_cell_balance_J":eb,"capture_sha256":ident((caps/(op+".json")).read_bytes())}

    capture=read(caps/"layered_controls.json");revisions.add(capture["source"]["revision"]);rows=capture["result"]["cases"]
    assert [(x["operation"],x["code"]) for x in rows]==[("cancel_layered","CANCELLED"),("traits","OK")]
    c=rows[0]; obs=c["step_observation"];d=spec["operations"]["layered_space_1"]
    initial,watts,mass,gamma,powers=law(d); new=obs["temperature"]["values"];power=obs["face_power"]["values"];dt=obs["time_s"]
    assert obs["completed_steps"]==1 and dt==0.390625 and len(new)==6 and len(power)==7
    orig=powers(initial);actual=powers(new);ep=error(actual,power)
    face=[dt*(a+b)/2 for a,b in zip(orig,actual,strict=True)]
    q=geometric_trapezoid(0,dt,dt,gamma);cell=[m*(b-a)-w*q-face[k]+face[k+1] for k,(a,b,m,w) in enumerate(zip(initial,new,mass,watts,strict=True))]
    eb=max(map(abs,cell))
    assert eb<=limits["cell_balance_J"] and ep<=limits["power_W"]
    assert len(revisions)==1
    return {"scope":"Independent scalar comparison with actual native fields and exact source trapezoids",
            "status":"PASS","producer_revision":next(iter(revisions)),"cases":groups,
            "first_step":{"max_lumped_CN_residual_J":eb,"max_face_power_error_W":ep,"cells":6,"faces":7,
                          "cancel_capture_sha256":ident((caps/"layered_controls.json").read_bytes())}}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("captures",type=Path);p.add_argument("repository",type=Path);args=p.parse_args()
    print(json.dumps(review(args.captures,args.repository),allow_nan=False,sort_keys=True,indent=2))
