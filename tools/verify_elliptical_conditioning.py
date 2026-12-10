"""Independent integer-stream, scalar Gaussian/t transformation, and complete study replay."""
from decimal import Context, Decimal, localcontext
from fractions import Fraction
from itertools import combinations, permutations, product
import math
from pathlib import Path
from statistics import NormalDist

from asc.contracts import require
from asc.numerical_arrays import binding
from asc.registered_results import canonical, checked_json
from asc.statistical_arrays import unpack_statistical

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "trials/elliptical_conditioning_v1.json"
REGISTERED = "f8986cd0fc45fbc5d286cf3ee66b6e71822b41ab7d3bb45718ce99e408a4892b"
VERIFIER = "ASC-ELLIPTICAL-REPLAY-R41A03-1"
NORMAL = NormalDist()
STATE_NAMES = ("initial", "checkpoint", "final", "restored_final")


def _spec():
    return checked_json(FIXTURE, 12277, REGISTERED)


def _coefficient(value):
    require(type(value) in (float, int), "Invalid reference coefficient")
    try:
        binary = float(value)
    except OverflowError as exc:
        raise ValueError("Nonfinite reference coefficient") from exc
    require(math.isfinite(binary), "Nonfinite reference coefficient")
    require(binary == value, "Inexact reference coefficient")
    return Fraction(binary)


def _symmetric_matrix(values):
    require(type(values) is list and len(values) in (2, 3)
            and all(type(row) is list and len(row) == len(values) for row in values),
            "Reference matrix shape")
    a = [[_coefficient(value) for value in row] for row in values]
    require(all(a[i][j] == a[j][i] for i, j in combinations(range(len(a)), 2)),
            "Asymmetric reference scatter")
    return a


def _minor2(a, i, j):
    return a[i][i] * a[j][j] - a[i][j] ** 2


def _det3(a):
    return (a[2][2] * _minor2(a, 0, 1) - a[1][1] * a[0][2] ** 2
            + 2 * a[0][1] * a[0][2] * a[1][2] - a[0][0] * a[1][2] ** 2)


def _reference_lower(scatter):
    """Fixed 2D/3D lower square root, obtained from leading and bordered minors."""
    a = _symmetric_matrix(scatter)
    first = a[0][0]
    second = _minor2(a, 0, 1)
    last = _det3(a) if len(a) == 3 else second
    require(first > 0 and second > 0 and last > 0, "Reference scatter is not positive definite")

    def decimal_ratio(value):
        return Decimal(value.numerator) / Decimal(value.denominator)

    with localcontext(Context(prec=80)):
        root = decimal_ratio(first).sqrt()
        factor = [[root, Decimal(0)], [decimal_ratio(a[1][0]) / root, decimal_ratio(second / first).sqrt()]]
        if len(a) == 3:
            for row in factor:
                row.append(Decimal(0))
            border = first * a[2][1] - a[1][0] * a[2][0]
            factor.append([decimal_ratio(a[2][0]) / root,
                           decimal_ratio(border) / decimal_ratio(first * second).sqrt(),
                           decimal_ratio(last / second).sqrt()])
        lower = [[float(x) for x in row] for row in factor]
    require(all(math.isfinite(y) and (x == 0 or y != 0)
                for r, s in zip(factor, lower, strict=True) for x, y in zip(r, s, strict=True)),
            "Unresolved reference square root")
    return lower


def _verify_law(report, law_name, spec):
    """Derive the four registered law descriptors from the shared parent and one observation."""
    require(law_name in ("g3", "t6", "g_cond", "t_cond"), "Unknown reference law")
    require(all(field in report for field in ("df", "location", "scatter", "covariance")),
            "Missing reference law field")
    base = spec["base"]
    parent = _symmetric_matrix(base["scatter"])
    require(len(parent) == 3 and type(base["location"]) is list and len(base["location"]) == 3,
            "Reference parent dimensions")
    require(parent[0][0] > 0 and _minor2(parent, 0, 1) > 0 and _det3(parent) > 0,
            "Reference parent is not positive definite")
    mu = [_coefficient(v) for v in base["location"]]
    df = 6 if law_name in ("t6", "t_cond") else None
    scatter = parent
    if law_name in ("g_cond", "t_cond"):
        j = base["observed_index"]
        require(type(j) is int and 0 <= j < len(parent), "Reference observed coordinate")
        retained = [i for i in range(len(mu)) if i != j]
        variance = parent[j][j]
        innovation = _coefficient(base["observed_value"]) - mu[j]
        mu = [mu[i] + parent[i][j] * innovation / variance for i in retained]
        scale = Fraction(1)
        if df is not None:
            scale = (df + innovation ** 2 / variance) / (df + 1)
            df += 1
        scatter = [[scale * (parent[i][k] * variance - parent[i][j] * parent[j][k]) / variance
                    for k in retained] for i in retained]
    require(type(report["df"]) is type(df) and report["df"] == df,
            "Reference law degrees of freedom")
    require(type(report["location"]) is list and len(report["location"]) == len(mu)
            and all(_coefficient(x) == float(y) for x, y in zip(report["location"], mu, strict=True)),
            "Reference law location")
    actual = _symmetric_matrix(report["scatter"])
    require(actual[0][0] > 0 and _minor2(actual, 0, 1) > 0 and (len(actual) == 2 or _det3(actual) > 0),
            "Reference scatter is not positive definite")
    rounded = [[float(value) for value in row] for row in scatter]
    require(actual == rounded, "Reference law scatter")

    cov = _symmetric_matrix(report["covariance"])
    require(all(cov[i][i] >= 0 for i in range(len(cov))) and
            all(_minor2(cov, i, j) >= 0 for i, j in combinations(range(len(cov)), 2)) and
            (len(cov) == 2 or _det3(cov) >= 0), "Reference law covariance is not positive semidefinite")
    # V1 reports covariance from stored binary64 scatter and its rounded multiplier.
    multiplier = 1.0 if df is None else df / (df - 2)
    require(cov == [[value * multiplier for value in row] for row in rounded], "Reference law covariance")


def philox_block(counter, low, high):
    """Replay ten Philox4x64 rounds without importing unrelated production mathematics."""
    mask = (1 << 64) - 1
    a, b, c, d = counter, 0, 0, 0
    for _ in range(10):
        p = 0xD2E7470EE14C6C93 * a
        q = 0xCA5A826395121157 * c
        a, b, c, d = (q >> 64) ^ b ^ low, q & mask, (p >> 64) ^ d ^ high, p & mask
        low = (low + 0x9E3779B97F4A7C15) & mask
        high = (high + 0xBB67AE8584CAA73B) & mask
    return [a, b, c, d]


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
    _verify_law(report, record["case"], spec)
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
    L=_reference_lower(case["scatter"])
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
    return {"status":"PASS","verifier":VERIFIER,"operation":op,"sample_rows":len(rows),"result_bytes":len(canonical(report))}


def _case_checks(name, rows, spec):
    case, family = spec["cases"][name], spec["family"]
    d = case["dimension"]
    n = len(rows)
    require(n == family["sample_size"], "Missing case samples")
    L = _reference_lower(case["scatter"])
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
    L=_reference_lower(scatter)
    selected=rows[:8]
    reference=[quadratic(x,L) for x in selected]
    max_error=0.
    for order in permutations(range(3)):
        for sign in product((1,-1), repeat=3):
            changed=[[sign[i]*sign[j]*scatter[a][b] for j,b in enumerate(order)] for i,a in enumerate(order)]
            factor=_reference_lower(changed)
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
            "verifier":VERIFIER,"comparisons":64,"sample_rows":sum(map(len,grouped.values())),"shards":len(order),
            "family_alpha":spec["family"]["family_alpha"],"checks":checks,"downstream":downstream,"coordinate_invariants":invariants,
            "scope":spec["scope"],"empirical_validation":"NOT_APPLICABLE","production_enabled":False}
