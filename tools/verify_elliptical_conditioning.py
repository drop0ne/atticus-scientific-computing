"""Independent integer-stream, scalar Gaussian/t transformation, and complete study replay."""
from itertools import permutations, product
import math
from pathlib import Path
from statistics import NormalDist

from asc.contracts import require
from asc.elliptical import factor_scatter
from asc.numerical_arrays import binding
from asc.registered_results import canonical, checked_json
from asc.statistical_arrays import unpack_statistical
from tools.verify_statistical_foundations import philox_block

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "trials/elliptical_conditioning_v1.json"
REGISTERED = "f8986cd0fc45fbc5d286cf3ee66b6e71822b41ab7d3bb45718ce99e408a4892b"
NORMAL = NormalDist()
STATE_NAMES = ("initial", "checkpoint", "final", "restored_final")


def _spec():
    return checked_json(FIXTURE, 12277, REGISTERED)


def _state(n, low, high):
    blocks = (n+3)//4
    return {"bit_generator":"Philox","buffer_pos":(n-1)%4+1,"buffer":philox_block(blocks,low,high) if n else [0]*4,
            "state":{"key":[low,high],"counter":[blocks,0,0,0]},"uinteger":0,"has_uint32":0}


def _transform(uvw, case, lower):
    d, df = case["dimension"], case["df"]
    require(all(0 < x < 1 for x in uvw), "Invalid uniform endpoint")
    normals = [NORMAL.inv_cdf(u) for u in uvw[:d]]
    scale = 1.
    if df is not None:
        chi = math.fsum(-2*math.log1p(-u) for u in uvw[d:d+3])
        if df == 7:
            chi += NORMAL.inv_cdf(uvw[-1])**2
        require(chi > 0 and math.isfinite(chi), "Invalid scalar mixture")
        scale = math.sqrt(df/chi)
    return [mu + scale*math.fsum(a*z for a,z in zip(row,normals,strict=True))
            for mu,row in zip(case["location"],lower,strict=True)]


def _cdf(val, df):
    """Analytic t CDF through integration of cos^(df-1) on atan(x/sqrt(df))."""
    if df is None:
        return math.erfc(-val/math.sqrt(2))/2
    def integral(theta):
        s,c = math.sin(theta),math.cos(theta)
        n = (df-1)%2
        j = s if n else theta
        for m in range(n+2,df,2):
            j = (s*c**(m-1)+(m-1)*j)/m
        return j
    return .5 + .5*integral(math.atan(val/math.sqrt(df)))/integral(math.pi/2)


def _radial_cdf(q, d, df):
    if df is None:
        if d == 2:
            return -math.expm1(-q/2)
        return math.erf(math.sqrt(q/2))-math.sqrt(2*q/math.pi)*math.exp(-q/2)
    x = q/(q+df)
    if d == 2:
        return -math.expm1((df/2)*math.log1p(-x))
    # For F(3,6), the beta integrand is x^(1/2)*(1-x)^2.
    a = d/2
    return (x**a/a-2*x**(a+1)/(a+1)+x**(a+2)/(a+2))/(1/a-2/(a+1)+1/(a+2))


def _classify(sample, case, L, spec):
    centered = [v-mu for v,mu in zip(sample,case["location"],strict=True)]
    d, df = len(sample),case["df"]
    z = [v/math.sqrt(case["scatter"][i][i]) for i,v in enumerate(centered)]
    cdfs = [_cdf(x,df) for x in z]
    z_cut = spec["family"]["two_sided_tail_z"]
    tail = _cdf(-z_cut,df)
    guard = spec["tolerances"]["threshold_guard_probability"]
    require(all(abs(p-threshold)>guard for p in cdfs for threshold in (.5,tail,1-tail)),
            "Marginal threshold ambiguity")
    whitened = []
    for i,v in enumerate(centered):
        whitened.append((v-math.fsum(L[i][j]*w for j,w in enumerate(whitened)))/L[i][i])
    q = math.fsum(v*v for v in whitened)
    require(abs(_radial_cdf(q,d,df)-_radial_cdf(d,d,df))>guard,"Radial threshold ambiguity")
    events = {"orthant":all(v>0 for v in centered), "radial":q<=d}
    for i in range(d):
        events[f"tail_{i}"] = abs(z[i]) > z_cut
        for j in range(i):
            events[f"sign_{j}_{i}"] = (centered[i]>0) == (centered[j]>0)
    return cdfs,events


def _rows(report, op, spec):
    require(type(report) is dict and type(op) is str and op in spec["operations"], "Unknown elliptical result")
    record = spec["operations"][op]
    case, stream = spec["cases"][record["case"]], spec["stream"]
    metadata = {"schema":spec["result_schema"],"status":"PASS","operation":op,"fixture_sha256":REGISTERED,
                **record, **{k:case[k] for k in ("df","location","scatter","covariance")},
                "restart_verified":True,"scope":spec["scope"],"empirical_validation":"NOT_APPLICABLE","production_enabled":False}
    rest = {"chunks","restart_suffix_sha256","restored_suffix_sha256",*STATE_NAMES}
    require(set(report) == set(metadata) | rest and len(canonical(report)) <= spec["limits"]["result_bytes"],
            "Elliptical result fields or size")
    require(all(canonical(report[k])==canonical(v) for k,v in metadata.items()), "Elliptical identity")
    n,split,width=stream["rows_per_shard"],stream["restart_after_rows"],stream["chunk_rows"]
    w,d=case["consumed_per_row"],case["dimension"]
    low,high=stream["root_seed"],record["high_key"]
    for name,count in zip(STATE_NAMES,(0,w*split,w*n,w*n),strict=True):
        require(canonical(report[name])==canonical(_state(count,low,high)), "Elliptical Philox state")
    chunks=report["chunks"]
    require(type(chunks) is list and len(chunks)==n//width, "Elliptical chunk count")
    words=(word for ctr in range(1,(n*w+3)//4+1) for word in philox_block(ctr,low,high))
    L=factor_scatter(case["scatter"])
    sources,samples=[],[]
    tol=spec["tolerances"]
    for idx,ch in enumerate(chunks):
        require(type(ch) is dict and set(ch)=={"first_draw","sha256","source_uniforms","samples"}
                and type(ch["first_draw"]) is int and ch["first_draw"]==record["row_offset"]+idx*width,
                "Chunk identity or offset")
        require(ch["sha256"]==binding({k:v for k,v in ch.items() if k!="sha256"}), "Chunk digest")
        shape,raw=unpack_statistical(ch["source_uniforms"],["draw","variable"])
        xy_shape,xy=unpack_statistical(ch["samples"],["draw","variable"])
        require(shape==[width,w] and xy_shape==[width,d], "Elliptical axes or shape")
        for j in range(width):
            uniforms=raw[j*w:(j+1)*w]
            require(uniforms==[math.ldexp(next(words)>>11,-53) for _ in range(w)], "Philox word diverges")
            target=_transform(uniforms,case,L)
            sample=xy[j*d:(j+1)*d]
            require(all(math.isclose(a,b,abs_tol=tol["sample_absolute"],rel_tol=tol["sample_relative"])
                        for a,b in zip(sample,target,strict=True)), "Elliptical scalar transform")
            require(_classify(sample,case,L,spec)[1] == _classify(target,case,L,spec)[1], "Reference classification mismatch")
            sources.append(uniforms); samples.append(sample)
    require(report["restart_suffix_sha256"]==report["restored_suffix_sha256"]==binding([sources[split:],samples[split:]]),
            "Elliptical restart binding")
    return samples


def verify(report, operation=None):
    require(type(report) is dict, "Expected elliptical result")
    op=operation if operation is not None else report.get("operation")
    rows=_rows(report,op,_spec())
    return {"status":"PASS","operation":op,"sample_rows":len(rows),"result_bytes":len(canonical(report))}


def _case_checks(name, rows, spec):
    case, family = spec["cases"][name], spec["family"]
    d = case["dimension"]
    n = len(rows)
    require(n == family["sample_size"], "Missing case samples")
    L = factor_scatter(case["scatter"])
    classified = [_classify(row,case,L,spec) for row in rows]
    observed_counts = {test:sum(bits[test] for _,bits in classified) for test in case["binomial_regions"]}
    cols = list(zip(*rows, strict=True))
    checks = []
    for i, values in enumerate(cols):
        p = sorted(cdfs[i] for cdfs,_ in classified)
        gap=max(max(abs(v-j/n),abs(v-(j+1)/n)) for j,v in enumerate(p))
        bound=family["dkw_bound"]
        checks.append({"test":f"dkw_{i}","observed":gap,"bound":bound,"pass":gap<=bound})
        for j in range(i+1):
            key=f"moment_{j}_{i}"
            value=math.fsum((v-case["location"][i])*(z-case["location"][j]) for v,z in zip(values,cols[j],strict=True))/n
            r=case["moments"][key]
            checks.append({"test":key,"observed":value,**r,"pass":abs(value-r["target"])<=r["halfwidth"]})
        r=case["moments"][f"mean_{i}"]
        mean=math.fsum(values)/n
        checks.append({"test":f"mean_{i}","observed":mean,**r,"pass":abs(mean-r["target"])<=r["halfwidth"]})
    for test,r in case["binomial_regions"].items():
        k=observed_counts[test];lo,hi=r["inclusive"]
        checks.append({"test":test,"observed":k,**r,"pass":lo<=k<=hi})
    return checks


def _signed_permutations(rows, case, tolerance):
    """Check actual paired coordinates against all signed relabelings on eight fixed original rows."""
    def quadratic(sample, lower):
        v=[]
        for i,x in enumerate(sample):
            v.append((x-math.fsum(lower[i][j]*v[j] for j in range(i)))/lower[i][i])
        return math.fsum(z*z for z in v)
    scatter=case["scatter"]
    L=factor_scatter(scatter)
    selected=rows[:8]
    reference=[quadratic(x,L) for x in selected]
    max_error=0.
    for order in permutations(range(3)):
        for sign in product((1,-1), repeat=3):
            changed=[[sign[i]*sign[j]*scatter[a][b] for j,b in enumerate(order)] for i,a in enumerate(order)]
            factor=factor_scatter(changed)
            for sample,radius in zip(selected,reference,strict=True):
                permuted=[sign[i]*sample[j] for i,j in enumerate(order)]
                observed=quadratic(permuted,factor)
                require(math.isclose(radius,observed,abs_tol=tolerance,rel_tol=tolerance),"Signed permutation radius")
                max_error=max(max_error,abs(radius-observed))
    return {"coordinate_permutations":6,"coordinate_sign_choices":8,"selected_original_rows":8,
            "radius_comparisons":384,"maximum_absolute_difference":max_error}


def verify_study(results):
    """Accept only the complete, ordered 32-shard synthetic hypothesis family."""
    spec=_spec()
    order=sorted(spec["operations"],key=lambda k:(spec["operations"][k]["case_index"],spec["operations"][k]["shard_index"]))
    require(type(results) is dict and list(results)==order, "Incomplete or reordered elliptical family")
    grouped={name:[] for name in spec["families_order"]}
    for op,result in results.items():
        rec=spec["operations"][op]
        require(len(grouped[rec["case"]])==rec["row_offset"], "Noncontiguous study rows")
        grouped[rec["case"]].extend(_rows(result,op,spec))
    checks={name:_case_checks(name,rows,spec) for name,rows in grouped.items()}
    require(sum(len(items) for items in checks.values())==spec["family"]["comparisons"], "Family coverage")
    from tools.elliptical_synthetic_bridge import evaluate
    downstream=evaluate(results["elliptic_t6_0"])
    invariants={name:_signed_permutations(grouped[name],spec["cases"][name],spec["tolerances"]["sample_absolute"])
                for name in ("g3","t6")}
    return {"status":"PASS" if all(c["pass"] for items in checks.values() for c in items) else "FAIL_OR_INCONCLUSIVE",
            "comparisons":64,"sample_rows":sum(map(len,grouped.values())),"shards":len(order),
            "family_alpha":spec["family"]["family_alpha"],"checks":checks,"downstream":downstream,"coordinate_invariants":invariants,
            "scope":spec["scope"],"empirical_validation":"NOT_APPLICABLE","production_enabled":False}
