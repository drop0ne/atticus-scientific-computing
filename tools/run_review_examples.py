"""Check three fixed, dimensionless ASC research examples. No input or dispatch.

The Student-t example calls the accepted revision's pure calculation kernel
on its existing identity fixture. It neither proposes nor restores an event.
The matrix example calls the existing exact developer operations directly.
See docs/REVIEW_EXAMPLES.md for derivations and limits.
"""
from fractions import Fraction
import json
from pathlib import Path
import struct
import sys


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This demonstration accepts no arguments.")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asc.dev_matrix import compute_matrix, verify_matrix
from asc.large_kernel import condition


def _check(predicate, stage):
    if not predicate:
        raise ValueError(stage)


def _same(left, right, stage):
    def frame(obj):
        return json.dumps(obj, sort_keys=True, allow_nan=False)
    _check(frame(left) == frame(right), stage)


def _word(x):
    return struct.pack(">d", x).hex()


def _diagonal(n, diagonal, zero):
    return [[diagonal if i == j else zero for j in range(n)] for i in range(n)]


def _pair(x):
    return [hex(x.numerator), hex(x.denominator)]


def _request():
    zero = _word(0)
    return dict(schema="ASC-LARGE-REQUEST-1",
                parent=dict(coordinates=list("ABCDEF"), family="STUDENT_T", units="1",
                            df=2, location=[zero]*6, scatter=_diagonal(6, _word(1), zero)),
                observations=[dict(coordinate=name, value=_word(value))
                              for name, value in zip("DEF", (1, 2, 1), strict=True)])


def _review_student(capture):
    """Identity-block calculation using rational numbers and Python rounding."""
    delta = 1**2 + 2**2 + 1**2
    df = 2 + 3
    scale = Fraction(2 + delta, df)
    factor = Fraction(df, df - 2)
    variance = scale * factor
    # Round both operands before the product in the stored route.
    once = _word(float(variance))
    stored = _word(float(scale) * float(factor))
    zero = _word(0)
    _same([once, stored], ["4005555555555555", "4005555555555556"], "binary64 model")
    direct = capture["direct"]
    _same(direct["delta"], _pair(delta), "squared distance")
    _same(direct["solves"], [[_pair(v)] + [_pair(0)]*3 for v in (1, 2, 1)], "four columns")
    _same(capture["residuals"], [{"exact": _pair(0)}]*4, "residuals")
    _same(direct["exact"], dict(coordinates=list("ABC"), df=df, location=[_pair(0)]*3,
                                schur=_diagonal(3, _pair(1), _pair(0)),
                                scatter=_diagonal(3, _pair(scale), _pair(0)),
                                covariance=_diagonal(3, _pair(variance), _pair(0))),
          "exact conditional law")
    _same(direct["exact_covariance_one_round"], _diagonal(3, once, zero), "one rounding")
    _same(direct["words"], dict(coordinates=list("ABC"), df=df, location=[zero]*3,
                                schur=_diagonal(3, _word(1), zero),
                                scatter=_diagonal(3, _word(float(scale)), zero),
                                covariance=_diagonal(3, stored, zero)), "stored law")
    return dict(df=df, scatter_diagonal=str(scale), covariance_diagonal=str(variance),
                one_round=once, from_stored=stored,
                word_distance=int(stored, 16) - int(once, 16))


def _matrix(rows):
    return dict(type="matrix", rows=len(rows), columns=len(rows[0]),
                values=[[dict(type="rational", numerator=str(v), denominator="1")
                         for v in row] for row in rows])


def _review_systems():
    """Check an invertible two-column solve and two rank-one classifications."""
    a, b = _matrix([[1, 2], [0, 1]]), _matrix([[2, 0], [1, 3]])
    result = compute_matrix("solve", a, b)
    # Back substitution gives x2=b2 and x1=b1-2*b2 in each column.
    x = [[0, -6], [1, 3]]
    _same(result, _matrix(x), "two-column result")
    _check(verify_matrix("solve", a, b, result), "two-column verification")

    a = _matrix([[1, 2], [2, 4]])
    direction = [[-2], [1]]
    origin = [[3], [0]]
    for right, consistent in ((6, True), (7, False)):
        b = _matrix([[3], [right]])
        got = compute_matrix("solve_general", a, b, revision="2")
        expected = dict(type="linear_solution", rank=1,
                        classification="AFFINE" if consistent else "INCONSISTENT",
                        augmented_rank=1 if consistent else 2,
                        free_columns=[1] if consistent else [],
                        particular=_matrix(origin) if consistent else None,
                        nullspace_basis=[_matrix(direction)] if consistent else [],
                        inconsistency_witness=None if consistent else _matrix(direction))
        _same(got, expected, "rank-one classification or certificate")
        _check(verify_matrix("solve_general", a, b, got, revision="2"), "certificate verification")
    return dict(two_rhs_solution=x, affine_origin=[3, 0], null_vector=[-2, 1],
                inconsistency_witness=[-2, 1])


def _regression():
    """Use two generated response columns to expose information lost in X^T y."""
    axis = (-1, 0, 1)
    fit = tuple(2 + x for x in axis)
    residual = (1, -2, 1)
    alt = tuple(a + b for a, b in zip(fit, residual, strict=True))
    gram = [[3, 0], [0, 2]]
    rhs = [[sum(y) for y in (fit, alt)],
           [sum(x * v for x, v in zip(axis, y, strict=True)) for y in (fit, alt)]]
    _same(rhs, [[6, 6], [2, 2]], "normal equations")
    a, b = _matrix(gram), _matrix(rhs)
    result = compute_matrix("solve", a, b)
    _same(result, _matrix([[2, 2], [1, 1]]), "regression coefficients")
    _check(verify_matrix("solve", a, b, result), "regression residual")
    energy = [sum(t*t for t in y) for y in (fit, alt)]
    raw = [sum((v-2-x)**2 for x, v in zip(axis, y, strict=True)) for y in (fit, alt)]
    _same(energy, [14, 20], "response energies")
    _same(raw, [0, 6], "row residuals")
    _same(raw, [e-14 for e in energy], "residual identity")

    # The same loss of information occurs at degree five. Rebuild the
    # moment system on 0,...,20. Only aggregate response energies are stored.
    g = [[sum(x**(i+j) for x in range(21)) for j in range(6)] for i in range(6)]
    betas = [[1]*6, [1]*6, [3, -2, 1, 1, 1, 1]]
    proof = [sum(sum(c*x**k for k, c in enumerate(beta))**2 for x in range(21))
             for beta in betas]
    projections = [[sum(u*v for u, v in zip(row, beta, strict=True))
                    for row in g] for beta in betas]
    _same(projections[0], projections[1], "common projection")
    moments = [26990173657159, 26990257211427, 26988932293753]
    sums = [x-y for x, y in zip(moments, proof, strict=True)]
    _same(sums, [0, 83554268, 83554268], "aggregate residuals")
    return dict(axis=axis, responses=[fit, alt], gram=gram, rhs=rhs,
                intercept=2, slope=1, energies=energy, sse=raw, aggregate_sse=sums)


def review():
    """Fail on any mismatch. Return results only after all three examples pass."""
    student = _review_student(condition(_request()))
    systems = _review_systems()
    return dict(scope="FIXED_DEVELOPER_EXAMPLES", student=student, systems=systems,
                regression=_regression(), status="PASS")


if __name__ == "__main__":
    print(json.dumps(review(), indent=2, sort_keys=True))
