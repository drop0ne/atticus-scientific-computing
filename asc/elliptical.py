"""Dimensionless real Gaussian and Student scatter/conditioning for one to three coordinates."""
from fractions import Fraction
from itertools import combinations
import math

from asc.contracts import require


def _number(value):
    require(type(value) in (int, float), "Expected a real coefficient")
    try:
        f = float(value)
    except OverflowError as exc:
        raise ValueError("Unrepresentable coefficient") from exc
    require(math.isfinite(f) and (type(value) is float or int(f) == value), "Unrepresentable coefficient")
    return f


def classify_scatter(scatter, *, correlation=False):
    """Classify an exactly symmetric small scatter by all principal minors of its binary64 entries."""
    require(type(scatter) is list and 1 <= len(scatter) <= 3, "Scatter dimension")
    n = len(scatter)
    require(all(type(row) is list and len(row) == n for row in scatter), "Scatter shape")
    a = [[Fraction.from_float(_number(x)) for x in row] for row in scatter]
    require(all(a[i][j] == a[j][i] for i in range(n) for j in range(i)), "Asymmetric scatter")
    require(not correlation or all(a[i][i] == 1 for i in range(n)), "Correlation diagonal")
    minors = [a[i][i] for i in range(n)]
    for i, j in combinations(range(n), 2):
        minors.append(a[i][i]*a[j][j] - a[i][j]**2)
    if n == 3:
        x,y,z = a[0][0],a[1][1],a[2][2]
        u,v,w = a[0][1],a[0][2],a[1][2]
        minors.append(x*y*z+2*u*v*w-x*w*w-y*v*v-z*u*u)
    if min(minors) < 0:
        return "INDEFINITE"
    return "PSD_SINGULAR" if 0 in minors else "POSITIVE_DEFINITE"


def factor_scatter(scatter):
    """Return a finite lower Cholesky factor. Strict PD is required on this sampling path."""
    require(classify_scatter(scatter) == "POSITIVE_DEFINITE", "Strict PD scatter required")
    n = len(scatter)
    lower = [[0.0]*n for _ in scatter]
    for i in range(n):
        for j in range(i+1):
            v = _number(scatter[i][j]) - math.fsum(lower[i][k]*lower[j][k] for k in range(j))
            require(math.isfinite(v) and (i != j or v > 0), "Factor is not numerically resolved")
            lower[i][j] = math.sqrt(v) if i == j else v/lower[j][j]
            require(math.isfinite(lower[i][j]), "Nonfinite Cholesky factor")
    return lower


def covariance(scatter, df):
    """Map Gaussian or finite-variance t scatter to covariance. Undefined t moments return None."""
    require(classify_scatter(scatter) != "INDEFINITE", "Indefinite scatter")
    require(df is None or type(df) is int and 1 <= df <= 1000, "Degrees of freedom")
    if df is not None and df <= 2:
        return None
    scale = 1.0 if df is None else df/(df-2)
    return [[_number(scale*_number(x)) for x in row] for row in scatter]


def _law_covariance(scatter, df):
    """Check the v1 rounded covariance for a law already classified as strictly PD."""
    result = covariance(scatter, df)
    if df is not None and result is not None:
        require(classify_scatter(result) == "POSITIVE_DEFINITE",
                "Law covariance loses positive definiteness in binary64")
    return result


def _round_conditional(value):
    """Round an exact result to binary64, refusing overflow or loss of a nonzero value."""
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("Conditional result exceeds binary64 range") from exc
    require(math.isfinite(result) and (result != 0.0 or value == 0),
            "Conditional result is not representable in binary64")
    return result


def _rounded_pd(matrix, scale):
    rounded = [[_round_conditional(value * scale) for value in row] for row in matrix]
    require(classify_scatter(rounded) == "POSITIVE_DEFINITE",
            "Conditional matrix loses positive definiteness in binary64")
    return rounded


def condition(location, scatter, df, observed_index, observed_value):
    """Condition on one observed coordinate, preserving original retained-coordinate order."""
    require(classify_scatter(scatter) == "POSITIVE_DEFINITE", "Strict PD scatter required")
    require(type(location) is list and len(location) == len(scatter) >= 2, "Location shape")
    require(type(observed_index) is int and 0 <= observed_index < len(location), "Observed coordinate")
    require(df is None or type(df) is int and 1 <= df < 1000, "Conditional degrees of freedom")
    _law_covariance(scatter, df)
    # A one-coordinate conditioning block requires one scalar pivot solve. With
    # at most three coordinates, exact arithmetic on the supplied binary64 values
    # keeps the solve, Schur update and Student innovation in range at every scale.
    matrix = [[Fraction.from_float(_number(x)) for x in row] for row in scatter]
    means = [Fraction.from_float(_number(x)) for x in location]
    j = observed_index
    innovation = Fraction.from_float(_number(observed_value)) - means[j]
    keep = [i for i in range(len(means)) if i != j]
    variance = matrix[j][j]
    gain = [matrix[i][j] / variance for i in keep]
    mu = [_round_conditional(means[i] + weight * innovation)
          for i, weight in zip(keep, gain, strict=True)]
    schur = [[matrix[i][k] - weight * matrix[j][k] for k in keep]
             for i, weight in zip(keep, gain, strict=True)]
    new_df = None if df is None else df + 1
    scale = 1 if df is None else (df + innovation**2 / variance) / new_df
    conditional = _rounded_pd(schur, scale)
    return {"remaining": keep, "location": mu, "schur": _rounded_pd(schur, 1),
            "scatter": conditional, "df": new_df, "covariance": _law_covariance(conditional, new_df)}


def make_law(coordinates, location, scatter, df=None):
    """Describe an ordered identity-marginal elliptical law in bounded dimensionless coordinates."""
    require(type(coordinates) is list and all(type(x) is str and x.isascii() and x.isidentifier()
            and len(x)<=32 for x in coordinates) and len(set(coordinates))==len(coordinates),
            "Invalid coordinate identifiers")
    require(type(location) is list and len(location)==len(scatter)==len(coordinates), "Law dimensions")
    # Describing a law needs positive definiteness; factorization belongs to sampling.
    require(classify_scatter(scatter) == "POSITIVE_DEFINITE", "Strict PD scatter required")
    normalized=[[_number(x) for x in row] for row in scatter]
    return {"schema":"ASC-ELLIPTICAL-LAW-1","coordinates":coordinates.copy(),"units":"1",
            "location":[_number(x) for x in location],"scatter":normalized,"df":df,
            "family":"GAUSSIAN" if df is None else "STUDENT_T",
            "marginals":["IDENTITY"]*len(location),"covariance":_law_covariance(normalized,df),
            "scatter_convention":"ELLIPTICAL_SCALE_MATRIX",
            "covariance_convention":"GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
            "conditioning":None}


def _validate_law(law):
    require(type(law) is dict and all(k in law for k in ("coordinates","location","scatter","df","conditioning")),
            "Expected captured law descriptor")
    expected=make_law(law["coordinates"],law["location"],law["scatter"],law["df"])
    conditioning=law["conditioning"]
    if conditioning is not None:
        require(type(conditioning) is dict and conditioning.keys()=={"coordinate","value","parent_df"}
                and type(conditioning["coordinate"]) is str and conditioning["coordinate"] not in law["coordinates"]
                and type(conditioning["value"]) is float and math.isfinite(conditioning["value"])
                and (conditioning["parent_df"] is None and law["df"] is None or
                     type(conditioning["parent_df"]) is int and conditioning["parent_df"]+1==law["df"]),
                "Invalid conditional provenance")
    expected["conditioning"]=conditioning
    from asc.numerical_arrays import binding
    require(binding(law)==binding(expected),"Law descriptor mismatch")


def condition_law(law, coordinate, observed_value):
    """Condition the versioned law on an identified coordinate and retain explicit provenance."""
    _validate_law(law)
    require(coordinate in law["coordinates"], "Unknown observed coordinate")
    j=law["coordinates"].index(coordinate)
    result=condition(law["location"],law["scatter"],law["df"],j,observed_value)
    remaining=[law["coordinates"][i] for i in result["remaining"]]
    new=make_law(remaining,result["location"],result["scatter"],result["df"])
    new["conditioning"]={"coordinate":coordinate,"value":_number(observed_value),"parent_df":law["df"]}
    return new


def source_width(law):
    """Number of independent uniform words consumed per row by the registered scalar mixture."""
    _validate_law(law)
    # Sampling retains its original finite binary64 Cholesky admissibility check.
    factor_scatter(law["scatter"])
    require(law["df"] in (None,6,7),"Unsupported sampling degrees of freedom")
    return len(law["location"])+{None:0,6:3,7:4}[law["df"]]


def stream_descriptor(low, high, row_count, chunk_rows, restart_after_rows, words_per_row):
    """Describe a bounded Philox sampling schedule with complete serialized checkpoint states."""
    require(all(type(v) is int and 0<=v<2**64 for v in (low,high)), "Philox key words")
    require(all(type(v) is int for v in (row_count,chunk_rows,restart_after_rows,words_per_row))
            and 1<=row_count<=4096 and 1<=chunk_rows<=64 and row_count%chunk_rows==0
            and 0<restart_after_rows<row_count and 1<=words_per_row<=7,"Invalid stream schedule")
    return {"schema":"ASC-ELLIPTICAL-PHILOX-SCHEDULE-1","key_words":[low,high],"counter":0,
            "generator":"Philox4x64-10","ordering":"ROW_MAJOR","words_per_row":words_per_row,
            "row_count":row_count,"chunk_rows":chunk_rows,"restart_after_rows":restart_after_rows,
            "state_fields":["bit_generator","state","buffer","buffer_pos","has_uint32","uinteger"]}


def sample_from_uniforms(law, raw):
    """Map supplied open binary64 uniforms to ordered dimensionless observations; never draw or redraw."""
    import numpy as np
    from scipy.special import ndtri
    width=source_width(law)
    require(isinstance(raw,np.ndarray) and raw.dtype==np.float64 and raw.ndim==2
            and 1<=raw.shape[0]<=4096 and raw.shape[1]==width and np.all((raw>0)&(raw<1)),
            "Invalid uniform array or endpoint")
    d=len(law["location"])
    lower=np.linalg.cholesky(law["scatter"])
    values=ndtri(raw[:,:d]) @ lower.T
    df=law["df"]
    if df is not None:
        chi=-2*np.sum(np.log1p(-raw[:,d:d+3]),axis=1)
        if df==7:
            chi+=ndtri(raw[:,d+3])**2
        require(np.all(np.isfinite(chi)&(chi>0)), "Invalid shared scale")
        values*=np.sqrt(df/chi)[:,None]
    values+=law["location"]
    require(np.isfinite(values).all(), "Nonfinite sample")
    return values
