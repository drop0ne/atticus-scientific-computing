"""Ordered scalar research comparisons only, separate from simultaneous calls.

Compute both exact steps, then independently rebuild the second stored step
from rounded binary64 words. No v1 or provenance dispatch occurs here.
"""

from asc import block_conditioning as core


def _update(m, names, means, matrix, nu, j, innovation, mean_den, scatter_den,
            innovation_ratio):
    """Use one scalar pivot, keeping the denominators of each field common."""
    pivot = matrix[j][j]
    keep = [i for i in range(len(names)) if i != j]
    center = [m(m(means[i] * pivot) + m(matrix[i][j] * innovation)) for i in keep]
    schur = [[m(m(matrix[i][k] * pivot) - m(matrix[i][j] * matrix[j][k]))
              for k in keep] for i in keep]
    df = None if nu is None else nu + 1
    numerator, denominator = innovation_ratio
    scale = ((1, 1) if nu is None else
             (m(m(nu * denominator) + numerator), m(df * denominator)))
    return core._Targets(m, [names[i] for i in keep], df, center, m(mean_den * pivot),
                         schur, m(scatter_den * pivot), scale)


def _from_grid(m, names, means, matrix, nu, j, value):
    """The root and the second stored parent both use the 2^-1074 grid."""
    innovation = m(value - means[j])
    ratio = (m(innovation * innovation), m(core._D * matrix[j][j]))
    return _update(m, names, means, matrix, nu, j, innovation, core._D, core._D, ratio)


def _from_exact(m, first, j, value):
    """Compute the second exact target using first-step integer numerators."""
    u, v = first.mean_den, first.scatter_den
    multiplier, remainder = divmod(u, core._D)
    if m(remainder):
        raise ArithmeticError("First mean denominator is outside the grid")
    innovation = m(m(value * m(multiplier)) - first.means[j])
    ratio = (m(m(innovation * innovation) * v), m(m(u * u) * first.scatter[j][j]))
    return _update(m, first.names, first.means, first.scatter, first.df,
                   j, innovation, u, v, ratio)


def sequential(request):
    """Compare the exact and stored paths, retaining a representable prefix.

    Takes a decoded two-coordinate request, including SPD parents where
    direct representation fails. Invalid inputs and budget failures raise
    BlockRefusal. Never use this result as a simultaneous terminal law.
    """
    m = core._Meter()
    (names, means, matrix, nu, observed, values), _ = core._checked_inputs(m, request)
    first = _from_grid(m, names, means, matrix, nu, observed[0], values[0])
    j = first.names.index(names[observed[1]])
    second = _from_exact(m, first, j, values[1])
    exact = [first.exact(m), second.exact(m)]

    stored = []
    guard = "OK"
    try:
        core._stored_covariance(m, request["parent"]["scatter"], nu)
        intermediate = first.stored(m)
        stored.append(intermediate)
        location = [core._integer(m, x) for x in intermediate["location"]]
        scatter = core._map(intermediate["scatter"], lambda x: core._integer(m, x))
        final = _from_grid(m, first.names, location, scatter, first.df, j, values[1])
        stored.append(final.stored(m))
    except core.BlockRefusal as exc:
        if str(exc) != core._REP:
            raise
        guard = core._REP
    return m.finish(sequential_exact=exact, sequential_stored=stored, sequential_guard=guard)
