"""Independently replay the fixed statistical result with standard-library arithmetic."""
import argparse
from bisect import bisect_right
from decimal import Decimal, localcontext
from fractions import Fraction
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
from asc.uncertainty import _positive_semidefinite

FIXTURE = ROOT / "trials/statistical_foundations_v1.json"
DIGEST = "dc46ad60d686ff65140ca27ee14d8a3d57329c370928464bd8c23e519e529b8f"


def require(value, label):
    if not value:
        raise ValueError(label)


def near(actual, expected, label, atol=2e-13):
    require(type(actual) is float and math.isclose(actual, float(expected), rel_tol=2e-13, abs_tol=atol), label)


def vector(actual, expected, label):
    require(type(actual) is list and len(actual) == len(expected), label)
    for a, b in zip(actual, expected):
        near(a, b, label)


def _covariance(report, spec):
    """Construct rational means and raw second moments, including exact signed squared correlations."""
    require(len(report["covariance"]) == len(spec["cases"]), "covariance cases")
    exact = {}
    for mode, row in zip(spec["cases"], report["covariance"]):
        weighted = mode not in ("sample", "population")
        ids = [i for i, obs in enumerate(spec["observations"])
               if all(x is not None for x in obs) and (not weighted or spec["weights"][i])]
        w = [Fraction(spec["weights"][i] if weighted else 1) for i in ids]
        total = sum(w)
        correction = {"sample": 1, "frequency_sample": 1, "reliability_sample": sum(v*v for v in w)/total}.get(mode,0)
        denom = total-correction
        cols = list(zip(*(spec["observations"][i] for i in ids)))
        means = [sum(x*n for x,n in zip(c,w))/total for c in cols]
        cov = [[(sum(a*b*n for a,b,n in zip(c,d,w))-total*ma*mb)/denom
                for d,mb in zip(cols,means)] for c,ma in zip(cols,means)]
        require(_positive_semidefinite(cov), "exact covariance PSD")
        require(set(row) == {"mode","used_row_ids","denominator","mean","covariance","correlation"}
                and row["mode"] == mode and binding(row["used_row_ids"]) == binding(ids), "complete-case identity")
        near(row["denominator"], denom, "denominator")
        shape, actual = unpack_statistical(row["mean"], ["variable"])
        require(shape == [len(cols)], "mean shape")
        vector(actual, means, "rational means")
        shape, actual = unpack_statistical(row["covariance"], ["variable","covariable"])
        require(shape == [len(cols)]*2, "covariance shape")
        vector(actual, [v for c in cov for v in c], "rational covariance")
        rho = row["correlation"]
        require(type(rho) is list and len(rho)==len(cols) and all(type(r) is list and len(r)==len(cols)
                for r in rho), "correlation shape")
        signed_squares = []
        for i,c in enumerate(cov):
            sq = []
            for j,v in enumerate(c):
                prod = cov[i][i]*cov[j][j]
                if not prod:
                    require(rho[i][j] is None, "undefined correlation")
                    sq.append(None)
                else:
                    signed = v*abs(v)/prod
                    near(rho[i][j], math.copysign(math.sqrt(abs(signed)), signed), "exact correlation")
                    sq.append(str(signed))
            signed_squares.append(sq)
        exact[mode] = {"denominator": str(denom), "covariance": [[str(v) for v in c] for c in cov],
                       "signed_squared_correlation": signed_squares}
    checks = report["matrix_checks"]
    require(set(checks) == set(spec["psd_controls"]), "PSD controls")
    for name, matrix in spec["psd_controls"].items():
        row = checks[name]
        expected = {"singular": [0,2], "indefinite": [-0.5,1.75,1.75]}[name]
        vector(row["eigenvalues"],expected,"PSD spectrum")
        require(set(row) == {"eigenvalues","psd","repair","original_sha256"}
                and row["original_sha256"] == binding(matrix) and row["repair"] == "NONE"
                and row["psd"] is _positive_semidefinite([[Fraction(x) for x in r] for r in matrix]),
                "original PSD disposition")
    return exact


def philox_block(counter, low, high):
    """Ten Philox4x64 rounds evaluated with exact integer products; first 64-bit counter word only."""
    mask = (1 << 64)-1
    a,b,c,d = counter,0,0,0
    for _ in range(10):
        p = 0xD2E7470EE14C6C93*a
        q = 0xCA5A826395121157*c
        a,b,c,d = (q >> 64)^b^low, q & mask, (p >> 64)^d^high, p & mask
        low = (low + 0x9E3779B97F4A7C15) & mask
        high = (high + 0xBB67AE8584CAA73B) & mask
    return [a,b,c,d]


def _philox_state(pairs, low, high):
    blocks = (2*pairs+3)//4
    return {"bit_generator":"Philox", "state":{"counter":[blocks,0,0,0],"key":[low,high]},
            "buffer": philox_block(blocks,low,high) if blocks else [0]*4,
            "buffer_pos": (2*pairs-1)%4+1, "has_uint32":0,"uinteger":0}


def _cdf(name,x):
    if not 0 < x < 1:
        return float(x >= 1)
    if name == "X":
        return x
    # The triangle area below U+V=2x on the unit square.
    return ((2*x)**2 - 2*max(2*x-1,0)**2)/2


def _quantile(name,p):
    if name == "X":
        return p
    d = Decimal(str(p))
    if p > 0.5:
        return float(1-((1-d)/2).sqrt())
    return float((d/2).sqrt())


def _sampling(row, spec):
    require(set(row)=={"variables","stream","initial","checkpoint","final","restart_suffix_sha256","chunks","moments",
                       "cdf","quantiles","empirical_cdf","empirical_quantiles"} and row["variables"]==["X","Y"],
            "sample schema")
    keys = ("generator", "bit_generator", "root_seed", "spawn_path", "ordering", "key_words_little_endian",
            "sample_count", "checkpoint_after_pairs")
    require(binding(row["stream"]) == binding({k: spec[k] for k in keys}), "stream provenance")
    n, width, split = (spec[k] for k in ("sample_count","chunk_pairs","checkpoint_after_pairs"))
    low, high = spec["root_seed"], spec["spawn_path"][0]
    # Independently published Random123 known-answer vector for all-zero counter and key.
    require(philox_block(0,0,0) == [0x16554D9ECA36314C,0xDB20FE9D672D0FDC,0xD7E772CEE186176B,
                                    0x7E68B68AEC7BA23B], "Philox known answer")
    for key,k in (("initial",0),("checkpoint",split),("final",n)):
        require(binding(row[key])==binding(_philox_state(k,low,high)), "Philox "+key)
    require(type(row["chunks"]) is list and len(row["chunks"]) == n//width, "sample chunk count")
    words = [x for k in range(1,n//2+1) for x in philox_block(k,low,high)]
    pairs = []
    for i,chunk in enumerate(row["chunks"]):
        require(set(chunk) == {"first_draw","samples","sha256"} and type(chunk["first_draw"]) is int
                and chunk["first_draw"] == i*width and binding(chunk["samples"]) == chunk["sha256"], "chunk binding")
        shape, data = unpack_statistical(chunk["samples"], ["draw","variable"])
        require(shape == [width,2], "sample axes")
        for j in range(0,len(data),2):
            idx = 2*i*width+j
            u, v = [(w >> 11)*2.0**-53 for w in words[idx:idx+2]]
            actual = data[j:j+2]
            require(actual == [u,(u+v)/2], "Philox sample identity")
            pairs.append(actual)
    require(row["restart_suffix_sha256"] == binding(pairs[split:]), "restored suffix")
    xs,ys = zip(*pairs)
    moments = [math.fsum(xs)/n, math.fsum(ys)/n, math.fsum((x-.5)**2 for x in xs)/n,
               math.fsum((y-.5)**2 for y in ys)/n, math.fsum((x-.5)*(y-.5) for x,y in pairs)/n]
    vector(row["moments"], moments, "measured moments")
    family_epsilon = math.sqrt(math.log(2*spec["bonferroni_tests"]/spec["family_alpha"])/(2*n))
    targets = [.5,.5,1/12,1/24,1/24]
    for obs,ref,span in zip(moments,targets,[1,1,.25,.25,.5]):
        require(abs(obs-ref)<=span*family_epsilon, "Hoeffding moment family")
    dkw = {}
    for k in ("cdf","quantiles","empirical_cdf","empirical_quantiles"):
        require(set(row[k]) == {"X","Y"}, "marginal identities")
    for name,col in (("X",xs),("Y",ys)):
        data = sorted(col)
        grid, probabilities = spec["cdf_grid"], spec["quantile_probabilities"]
        vector(row["cdf"][name], [_cdf(name,x) for x in grid], "analytic CDF")
        vector(row["quantiles"][name],[_quantile(name,p) for p in probabilities],"analytic quantile")
        vector(row["empirical_cdf"][name],[bisect_right(data,x)/n for x in grid],"empirical CDF")
        vector(row["empirical_quantiles"][name],[data[max(0,math.ceil(p*n)-1)] for p in probabilities],
               "sample inverse empirical CDF")
        gap = max(max(abs(i/n-_cdf(name,x)),abs((i+1)/n-_cdf(name,x))) for i,x in enumerate(data))
        require(gap <= family_epsilon, "DKW marginal family")
        dkw[name] = gap
    return {"pairs":n,"chunks":len(row["chunks"]), "restart_after_pairs":split,"family_alpha":spec["family_alpha"],
            "family_epsilon":family_epsilon, "dkw":dkw,"observed_moments":moments}


def _dynamics(report, mark, ou):
    p = [[Fraction(v) for v in r] for r in mark["transition"]]
    require(len(report["markov"]) == len(mark["steps"]), "Markov cases")
    for steps, array in zip(mark["steps"],report["markov"]):
        law = [[Fraction(i==j) for j in range(3)] for i in range(3)]
        for _ in range(steps):
            law = [[sum(r[i]*p[i][j] for i in range(3)) for j in range(3)] for r in law]
        shape, data = unpack_statistical(array,["from_state","to_state"])
        require(shape == [3,3] and all(sum(r)==1 for r in law), "Markov normalization")
        expected = [float(v) for r in law for v in r]
        # These small dyadic powers and all intermediate sums are exactly representable.
        require(data == expected and all(0 <= v <= 1 for v in data), "Markov exact powers")
    cases = [(t,ou["sigma"]) for t in ou["dt"]]+[(ou["deterministic_dt"],0)]
    require(len(report["ou"]) == len(cases), "OU cases")
    with localcontext() as ctx:
        ctx.prec = 65
        dec = lambda x: Decimal(str(x))
        k,mu,x = (dec(ou[key]) for key in ("kappa","mu","x0"))
        for row,(dt,sigma) in zip(report["ou"],cases):
            require(set(row) == {"dt","sigma","mean","variance"} and binding([row["dt"],row["sigma"]]) ==
                    binding([dt,sigma]), "OU inputs")
            decay = (-k*dec(dt)).exp()
            m = mu+(x-mu)*decay
            v = dec(sigma)**2*(1-decay**2)/(2*k)
            near(row["mean"],m,"OU conditional mean")
            near(row["variance"],v,"OU conditional variance",1e-26 if dt==1e-12 else 2e-13)
            if dt == 0:
                require(row["mean"] == ou["x0"], "OU identity at zero time")
            if dt==0 or sigma==0:
                require(row["variance"]==0, "OU deterministic variance")


def verify(report):
    """Replay all returned fields, threshold family, exact covariance, dynamics and restart bindings."""
    raw = FIXTURE.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == DIGEST, "statistical registration")
    spec = json.loads(raw)
    require(set(report) == {"schema","status","fixture_sha256","numpy","scope","empirical_validation",
                            "covariance","matrix_checks","sampling","markov","ou","negative_controls","variable_ids","state_ids"}
            and report["schema"] == "ASC-STAT-FOUNDATIONS-RESULT-1" and report["status"] == "PASS"
            and report["fixture_sha256"]==DIGEST and report["numpy"] == spec["backend"]["numpy"]
            and report["variable_ids"] == spec["covariance"]["variable_ids"] and report["state_ids"] == spec["markov"]["state_ids"]
            and report["scope"]==spec["scope"] and report["empirical_validation"]==spec["empirical_validation"],
            "statistical result header")
    errors = ["invalid weights","no complete positive-weight rows","insufficient weight","invalid stochastic matrix",
              "invalid stochastic matrix","OU parameters","OU parameters","OU parameters","invalid quantile probability"]
    require(report["negative_controls"] == dict(zip(spec["negative_controls"],errors,strict=True)), "rejection controls")
    exact = _covariance(report,spec["covariance"])
    samples = _sampling(report["sampling"],spec["sampling"])
    _dynamics(report,spec["markov"],spec["ou"])
    return {"status":"VERIFIED","exact_covariances":exact,"sampling":samples,
            "markov_cases":len(report["markov"]),"ou_cases":len(report["ou"]),"execution_authenticity":"UNKNOWN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report",type=Path)
    with parser.parse_args().report.open("rb") as stream:
        payload = stream.read(65537)
    require(len(payload)<=65536,"statistical payload size")
    print(json.dumps(verify(json.loads(payload.decode("ascii"),object_pairs_hook=unique_object)),sort_keys=True))
