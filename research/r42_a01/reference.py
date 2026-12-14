"""Fixed R42-A01 research fixtures. Use --check to audit the registered bytes."""

import argparse
from fractions import Fraction as Q
from itertools import permutations
import json
import math
from pathlib import Path
import struct
from typing import NamedTuple


class Law(NamedTuple):
    axes: str
    location: list
    scatter: list
    df: int | None


class Refusal(ValueError):
    """A defined domain limit in a registered example."""


def inputs():
    dyadic = [[1, .5, -.25], [.5, 1, 0], [-.25, 0, 1]]
    coupled = [[1, .5, -.25], [.5, 1, .25], [-.25, .25, 1]]
    mixed = [[2.0**-1000, .5, -(2.0**-502)], [.5, 2.0**1000, 0], [-(2.0**-502), 0, 1]]
    tiny = [[1e-200, 5e-201, 0], [5e-201, 1e-200, 0], [0, 0, 1]]
    rho = 1 - 2.0**-53
    near = [[1, rho, 0], [rho, 1, 0], [0, 0, 1]]
    sub = [[2.0**-1074, 2.0**-537, 0], [2.0**-537, 2, 0], [0, 0, 1]]
    identity = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    zero = [0, 0, 0]
    for family, df in [('G', None), ('T', 6)]:
        yield family + '-DYADIC', Law('XYZ', zero, dyadic, df), 1, -1
        yield family + '-ROUND', Law('XYZ', [.1, -.2, .3], coupled, df), 1, -1
        yield family + '-MIXED', Law('XYZ', zero, mixed, df), 2.0**500, -1
    for df in [1, 2, 998, 999]:
        yield f'T-DF{df}', Law('XYZ', zero, dyadic, df), 1, -1
    yield 'G-TINY', Law('XYZ', zero, tiny, None), 1e-100, -1
    yield 'G-NEAR', Law('XYZ', zero, near, None), 1, -1
    yield 'G-UNDERFLOW', Law('XYZ', zero, sub, None), 1, -1
    yield 'T-OVERFLOW', Law('XYZ', zero, identity, 6), 2.0**520, -1


def as_dyadic(x):
    """Lift the actual finite binary64 input to a rational."""
    if type(x) not in (float, int) or not math.isfinite(x) or x != float(x):
        raise ValueError('fixture input is outside the binary64 domain')
    return Q.from_float(float(x))


def matrix_map(matrix, fn):
    return [[fn(value) for value in row] for row in matrix]


def check_pd(matrix):
    """Exact symmetric elimination for the fixed dimension, with positive pivots."""
    if matrix != [list(col) for col in zip(*matrix, strict=True)]:
        raise ValueError('asymmetric matrix')
    residual = matrix
    while residual:
        pivot = residual[0][0]
        if pivot <= 0:
            raise Refusal('NOT_POSITIVE_DEFINITE')
        residual = [[v - row[0] * w / pivot for v, w in zip(row[1:], residual[0][1:], strict=True)]
                    for row in residual[1:]]


def direct(law, observations):
    """Joint Y,Z reference via two right-hand sides of one exact 2x2 solve."""
    x, y, z = [law.axes.index(k) for k in 'XYZ']
    mu, m, df = law.location, law.scatter, law.df
    dy = observations['Y'] - mu[y]
    dz = observations['Z'] - mu[z]
    yy, yz, zz = m[y][y], m[y][z], m[z][z]
    det = yy * zz - yz * yz
    if yy <= 0 or det <= 0:
        raise Refusal('INVALID_OBSERVED_BLOCK')

    def solve(u, v):
        return (zz * u - yz * v) / det, (yy * v - yz * u) / det

    ay, az = solve(dy, dz)
    cy, cz = solve(m[y][x], m[z][x])
    delta = dy * ay + dz * az
    center = mu[x] + m[x][y] * ay + m[x][z] * az
    schur = m[x][x] - m[x][y] * cy - m[x][z] * cz
    spread = schur if df is None else schur * (df + delta) / (df + 2)
    return Law('X', [center], [[spread]], None if df is None else df + 2), delta, schur


def scalar(law, axis, value):
    """One step in exact arithmetic. Retain input order and use bordered minors."""
    mu, m, df = law.location, law.scatter, law.df
    b = law.axes.index(axis)
    keep = [i for i in range(len(mu)) if i != b]
    pivot = m[b][b]
    d = value - mu[b]
    center = [(mu[i] * pivot + m[i][b] * d) / pivot for i in keep]
    schur = [[(pivot * m[i][j] - m[i][b] * m[b][j]) / pivot for j in keep] for i in keep]
    scale = 1 if df is None else (df * pivot + d * d) / ((df + 1) * pivot)
    spread = matrix_map(schur, lambda v: v * scale)
    return Law(law.axes.replace(axis, ''), center, spread, None if df is None else df + 1), schur


def project(value, field):
    try:
        nearest = float(value)
    except OverflowError as exc:
        raise Refusal(field + '_OVERFLOW') from exc
    if not math.isfinite(nearest):
        raise Refusal(field + '_OVERFLOW')
    if value and nearest == 0:
        raise Refusal(field + '_UNDERFLOW')
    return Q.from_float(nearest)


def projected_matrix(matrix, field):
    result = matrix_map(matrix, lambda x: project(x, field))
    check_pd(result)
    return result


def covariance(law, stored):
    if law.df is None:
        return law.scatter
    if law.df <= 2:
        return None
    scale = Q(law.df, law.df - 2)
    if stored:
        scale = project(scale, 'MULTIPLIER')
    result = matrix_map(law.scatter, lambda x: x * scale)
    return projected_matrix(result, 'COVARIANCE') if stored else result


def word(x):
    return struct.pack('>d', float(x)).hex()


def fields(law, stored):
    encode = word if stored else str
    cov = covariance(law, stored)
    return {'coordinates': list(law.axes), 'df': law.df,
            'location': [encode(x) for x in law.location],
            'scatter': matrix_map(law.scatter, encode),
            'covariance': None if cov is None else matrix_map(cov, encode)}


def path(law, observed, order, target):
    """Predict two v1 descriptor boundaries while verifying the unrounded identity."""
    ideal = law
    for axis in order:
        ideal, _ = scalar(ideal, axis, observed[axis])
    if ideal != target:
        raise ArithmeticError('direct and sequential exact laws disagree')
    steps = []
    for axis in order:
        try:
            if law.df is not None and not 1 <= law.df < 1000:
                raise Refusal('DF_INPUT_LIMIT')
            child, schur = scalar(law, axis, observed[axis])
            center = [project(x, 'LOCATION') for x in child.location]
            spread = projected_matrix(child.scatter, 'SCATTER')
            raw = projected_matrix(schur, 'SCHUR')
            law = Law(child.axes, center, spread, child.df)
            steps.append({'observed': axis, 'schur': matrix_map(raw, word), 'child': fields(law, True)})
        except Refusal as exc:
            return {'status': 'REFUSE', 'steps': steps, 'refused_coordinate': axis, 'reason': str(exc)}
    errors = {'location': law.location[0] - target.location[0],
              'scatter': law.scatter[0][0] - target.scatter[0][0],
              'covariance': covariance(law, True)[0][0] - covariance(target, False)[0][0]}
    return {'status': 'ACCEPT', 'steps': steps, 'stored_minus_direct': {k: str(v) for k, v in errors.items()}}


def fixture(name, source, y, z):
    observed = {'Y': as_dyadic(y), 'Z': as_dyadic(z)}
    law = Law(source.axes, list(map(as_dyadic, source.location)),
              matrix_map(source.scatter, as_dyadic), source.df)
    check_pd(law.scatter)
    target, delta, schur = direct(law, observed)
    orders = {order: path(law, observed, order, target) for order in ('YZ', 'ZY')}
    if name.endswith('-ROUND'):
        if orders['YZ']['steps'][1]['child']['location'] == orders['ZY']['steps'][1]['child']['location']:
            raise ArithmeticError('missing rounding-order witness')
        axes = [''.join(p) for p in permutations('XYZ')]
    else:
        axes = ['XYZ']
    for label in axes[1:]:
        idx = [law.axes.index(k) for k in label]
        rotated = Law(label, [law.location[i] for i in idx],
                      [[law.scatter[i][j] for j in idx] for i in idx], law.df)
        if direct(rotated, observed) != (target, delta, schur):
            raise ArithmeticError('coordinate permutation changed direct reference')
        for order in orders:
            result = path(rotated, observed, order, target)
            if result['steps'][1]['child'] != orders[order]['steps'][1]['child']:
                raise ArithmeticError('coordinate permutation changed represented child')
    return {'id': name, 'input': fields(law, True), 'observed': {k: word(v) for k, v in observed.items()},
            'input_axis_orders': axes, 'direct_exact': fields(target, False),
            'direct_delta': str(delta), 'direct_schur': str(schur), 'orders': orders}


def build():
    records = [fixture(*spec) for spec in inputs()]
    refusals = {'T-DF999': 'DF_INPUT_LIMIT', 'G-UNDERFLOW': 'SCATTER_UNDERFLOW',
                'T-OVERFLOW': 'SCATTER_OVERFLOW'}
    for case in records:
        for order, result in case['orders'].items():
            if result.get('reason') != refusals.get(case['id']):
                raise ArithmeticError('incorrect refusal classification')
            if result['status'] == 'REFUSE':
                expected = order[1] if case['id'] == 'T-DF999' else 'Y'
                if result['refused_coordinate'] != expected:
                    raise ArithmeticError('incorrect refusal step')
    return {'schema': 'ASC-R42-A01-REFERENCE-1', 'units': '1', 'binary64': 'big-endian hex',
            'cases': records}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='check fixtures.json without changing it')
    args = parser.parse_args()
    data = json.dumps(build(), indent=2, sort_keys=True, allow_nan=False) + '\n'
    if args.check:
        if Path(__file__).with_name('fixtures.json').read_bytes() != data.encode('ascii'):
            raise SystemExit('fixture bytes differ')
        print('Exact identities, projected outcomes and registered fixture bytes verified.')
    else:
        print(data, end='')
