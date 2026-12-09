"""Additional preregistered A02 predicates, independent of ASC production code."""
from fractions import Fraction
from struct import pack, unpack

from tools.conditioning_r41a_reference import check_output, descriptor_covariance, positive_definite, require


def float_rank(value):
    """Return the monotone binary64 rank, counting the two signed zeros once."""
    bits, = unpack(">Q", pack(">d", value))
    sign = 1 << 63
    magnitude = bits & (sign - 1)
    return -magnitude if bits & sign else magnitude


def check_distances(actual, target, field):
    if isinstance(target, list):
        for index, value in enumerate(target):
            check_distances(actual[index], value, f"{field}[{index}]")
    elif isinstance(target, float):
        distance = abs(float_rank(actual) - float_rank(target))
        require(distance <= 8, field + ": ULP distance")


def check_matrix(matrix, field):
    require(all(row[j] == matrix[j][i] for i, row in enumerate(matrix)
                for j in range(i)), field + ": symmetry")
    require(positive_definite([[Fraction(x) for x in row] for row in matrix]),
            field + ": positive definiteness")


def check_case(case, observed):
    check_output(case, observed)
    if case["expected"]["status"] == "REFUSE":
        return
    target = case["expected"]["result"]
    for api, outcome in observed.items():
        result = outcome["result"]
        for field in target.keys() & result.keys():
            check_distances(result[field], target[field], api + "." + field)
        for field in ("scatter", "schur"):
            if field in result:
                check_matrix(result[field], api + "." + field)
        cov = result["covariance"]
        if cov is not None:
            require(all(row[j] == cov[j][i] for i, row in enumerate(cov)
                        for j in range(i)), api + ": covariance symmetry")
        require(cov == descriptor_covariance(result["scatter"], result["df"]),
                api + ": covariance derived from returned scatter")
        if api == "named":
            expected_fields = {"schema", "coordinates", "units", "location", "scatter", "df",
                               "family", "marginals", "covariance", "scatter_convention",
                               "covariance_convention", "conditioning"}
            require(set(result) == expected_fields, "named: law schema")
            require(result["scatter_convention"] == "ELLIPTICAL_SCALE_MATRIX" and
                    result["covariance_convention"] ==
                    "GAUSSIAN_EQUALS_SCATTER_OR_STUDENT_DF_OVER_DF_MINUS_TWO",
                    "named: scatter and covariance conventions")
            require(set(result["conditioning"]) == {"coordinate", "value", "parent_df"},
                    "named: conditioning schema")
            require(result["conditioning"]["value"] == float(case["observed_value"]),
                    "named: observed value")
