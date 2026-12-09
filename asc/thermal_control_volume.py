"""Finite-volume conductance and time advancement for fixed, source-bound thermal trials."""
import math
from numbers import Real


def _positive(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        return False
    try:
        return math.isfinite(value) and value > 0
    except OverflowError:
        return False


def _vector(values):
    """Accept real numeric scalar sequences and arrays, refusing implicit bool/string conversion."""
    import numpy as np
    if isinstance(values, (list, tuple)) and any(isinstance(x, bool) or not isinstance(x, Real) for x in values):
        raise ValueError("expected numeric thermal vector")
    raw = np.asarray(values)
    if raw.ndim != 1 or raw.dtype.kind not in "fiu":
        raise ValueError("expected numeric thermal vector")
    return raw.astype(float, copy=False)


def face_conductance(area, d_left, k_left, d_right, k_right):
    """Perfect-contact W/K for two half cells with positive SI distances, area and conductivities."""
    if not all(_positive(v) for v in (area, d_left, k_left, d_right, k_right)):
        raise ValueError("positive finite face geometry and conductivity required")
    resistance = d_left/k_left + d_right/k_right
    if not math.isfinite(resistance) or resistance <= 0:
        raise ValueError("unrepresentable face resistance")
    conductance = area / resistance
    if not math.isfinite(conductance) or conductance <= 0:
        raise ValueError("unrepresentable face conductance")
    return conductance


def conduction_matrix(cell_count, first, second, conductances):
    """Assemble an insulated positive W/K graph Laplacian from ordered neighboring cell pairs."""
    import numpy as np
    from scipy.sparse import coo_array

    n = cell_count
    if type(n) is not int or not 1 <= n <= 4096:
        raise ValueError("finite-volume cell budget")
    a, b = np.asarray(first), np.asarray(second)
    g = _vector(conductances)
    if (a.ndim != 1 or b.shape != a.shape or g.shape != a.shape or a.size > 3*n or
            a.dtype.kind not in "iu" or b.dtype.kind not in "iu" or
            np.any(a < 0) or np.any(b >= n) or np.any(a >= b) or not np.isfinite(g).all() or np.any(g <= 0)):
        raise ValueError("invalid finite-volume edge")
    pairs = a.astype(np.int64) * n + b
    if np.unique(pairs).size != pairs.size:
        raise ValueError("duplicate finite-volume edge")
    rows = np.concatenate((a, b, a, b))
    columns = np.concatenate((a, b, b, a))
    values = np.concatenate((g, g, -g, -g))
    return coo_array((values, (rows, columns)), shape=(n,n)).tocsr()


def crank_nicolson(capacity_J_K, conduction_W_K, dt_s):
    """Factor mass + dt*K/2 once; advance a cell field with an integrated source vector in J."""
    import numpy as np
    from scipy.sparse import diags_array, issparse
    from scipy.sparse.linalg import splu

    cap = _vector(capacity_J_K)
    if (cap.ndim != 1 or not 1 <= cap.size <= 4096 or np.any(cap <= 0) or not np.isfinite(cap).all() or
            not issparse(conduction_W_K) or conduction_W_K.shape != (cap.size,cap.size) or not _positive(dt_s)):
        raise ValueError("thermal mass, operator or timestep")
    matrix = conduction_W_K.tocsr()
    if matrix.dtype.kind not in "fiu" or matrix.nnz > 7*cap.size or not np.isfinite(matrix.data).all():
        raise ValueError("invalid finite sparse thermal operator")
    graph = matrix.tocoo()
    if (matrix != matrix.T).nnz or np.any(graph.data[graph.row != graph.col] > 0) or np.any(matrix.diagonal() < 0):
        raise ValueError("thermal operator sign or symmetry")
    imbalance = np.asarray(matrix.sum(axis=1)).ravel()
    absolute_sum = np.asarray(abs(matrix).sum(axis=1)).ravel()
    if np.any(imbalance < -16*np.finfo(float).eps*absolute_sum):
        raise ValueError("thermal mass, operator or timestep")
    mass = diags_array(cap, format="csr")
    solve = splu((mass + dt_s/2 * conduction_W_K).tocsc()).solve
    right = mass - dt_s/2 * conduction_W_K

    def advance(previous_K, added_J):
        u, q = _vector(previous_K), _vector(added_J)
        if u.shape != cap.shape or q.shape != cap.shape or not np.isfinite(u).all() or not np.isfinite(q).all():
            raise ValueError("thermal step field or source dimensions")
        return solve(right @ u + q)

    return advance


class LayeredRod:
    """Construct the face-aligned 1-D cell masses, oriented face laws and Dirichlet operator."""
    def __init__(self, descriptor):
        import numpy as np
        from scipy.sparse import diags_array
        from asc.thermal_problem import UnsupportedThermalProblem, validate_problem

        validate_problem(descriptor)
        if descriptor["schema"] != "ASC-THERMAL-CONTROL-VOLUME-1":
            raise UnsupportedThermalProblem("layered rod requires one-dimensional face coordinates")
        geom = descriptor["geometry"]
        area = geom["area_m2"]
        self.faces = np.asarray(geom["faces_m"], dtype=float)
        widths = np.diff(self.faces)
        self.centers = self.faces[:-1] + widths/2
        regions = descriptor["regions"]
        self.region = np.searchsorted([r["right_m"] for r in regions], self.centers)
        self.k = np.asarray([r["k_W_m_K"] for r in regions])[self.region]
        volumetric_capacity = np.asarray([r["C_J_m3_K"] for r in regions])[self.region]
        self.volume = area * widths
        self.capacity = volumetric_capacity * self.volume
        self.half_resistance = widths/(2 * self.k * area)
        self.contact_faces = [geom["faces_m"].index(r["right_m"]) for r in regions[:-1]]
        self.left_K, self.right_K = (descriptor["boundaries"][s]["temperature_K"] for s in ("left","right"))
        self.g = np.asarray([1/self.half_resistance[0],
            *(face_conductance(area, a/2, ka, b/2, kb) for a,ka,b,kb in
              zip(widths[:-1], self.k[:-1], widths[1:], self.k[1:], strict=True)),
            1/self.half_resistance[-1]])
        starts = np.arange(widths.size-1)
        laplacian = conduction_matrix(int(widths.size), starts, starts+1, self.g[1:-1])
        endpoints = np.zeros_like(self.centers)
        endpoints[0] += self.g[0]
        endpoints[-1] += self.g[-1]
        self.operator = laplacian + diags_array(endpoints, format="csr")
        self.lift_W = np.zeros_like(self.centers)
        self.lift_W[-1] = self.g[-1] * (self.right_K - self.left_K)
        if not all(np.isfinite(a).all() for a in (self.capacity, self.g, self.lift_W)):
            raise ValueError("unrepresentable layered geometry or coefficients")

    def powers(self, excess_K):
        """Return all oriented +x face powers (W), using supplied cell excess above the left end."""
        import numpy as np
        u = _vector(excess_K)
        if u.shape != self.centers.shape or not np.isfinite(u).all():
            raise ValueError("layered rod face field")
        full = np.r_[0., u, self.right_K-self.left_K]
        return -self.g * np.diff(full)

    def contacts(self, excess_K, powers):
        """Absolute interface temperatures from the upstream cell and signed half-cell drop."""
        import numpy as np
        u, p = _vector(excess_K), _vector(powers)
        if u.shape != self.centers.shape or p.shape != self.faces.shape or not np.isfinite(u).all() or not np.isfinite(p).all():
            raise ValueError("layered rod contact observables")
        return [float(self.left_K + u[i-1] - p[i]*self.half_resistance[i-1]) for i in self.contact_faces]
