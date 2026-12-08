"""Compare one fixed dimensionless three-point operator in CSR and dense storage."""
import json
from pathlib import Path
import sys
from time import perf_counter_ns

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asc.numerical_arrays import array, binding


SIZES = (8, 32, 64)
REPEATS = 5


def dirichlet_operator(n):
    """Return the positive dimensionless second-difference operator on 2 to 64 interior nodes."""
    if type(n) is not int or not 2 <= n <= 64:
        raise ValueError("unsupported Dirichlet grid")
    import numpy as np
    from scipy.sparse import diags_array

    return diags_array([-np.ones(n - 1), np.full(n, 2.0), -np.ones(n - 1)],
                       offsets=[-1, 0, 1], shape=(n, n), format="csr")


def run():
    """Apply the unscaled Dirichlet second difference to three manufactured fields."""
    import numpy as np
    import scipy

    if (np.__version__, scipy.__version__) != ("2.5.5", "1.18.1"):
        raise ValueError("wrong numerical libraries")
    cases = []
    for n in SIZES:
        start = perf_counter_ns()
        operator = dirichlet_operator(n)
        operator.sort_indices()
        csr_build = perf_counter_ns() - start
        start = perf_counter_ns()
        dense = operator.toarray()
        dense_build = perf_counter_ns() - start
        csr = {"row_ptr": operator.indptr.tolist(), "column": operator.indices.tolist(),
               "values": operator.data.tolist(), "shape": [n, n], "axes": ["equation", "space"],
               "units": "1", "dtype": "float64", "index_base": 0}
        fields = []
        for name in ("parabola", "alternating", "constant"):
            ii = np.arange(1, n + 1)
            if name == "parabola":
                x = ii * (n + 1 - ii)
            elif name == "alternating":
                x = np.where(ii % 2, -1, 1)
            else:
                x = np.ones(n)
            x = np.asarray(x, dtype=np.float64)
            costs = {"csr": [], "dense": []}
            for repeat in range(REPEATS):
                results = {}
                order = ("csr", "dense") if repeat % 2 == 0 else ("dense", "csr")
                for route in order:
                    op = operator if route == "csr" else dense
                    start = perf_counter_ns()
                    out = op @ x
                    costs[route].append(perf_counter_ns() - start)
                    results[route] = out
                if not np.array_equal(results["csr"], results["dense"]):
                    raise ValueError("dense and CSR products disagree")
            fields.append({"field": name, "input": array([n], ["space"], x.tolist()),
                           "result": array([n], ["equation"], results["csr"].tolist()), "matvec_ns": costs})
        cases.append({"n": n, "csr": csr, "csr_sha256": binding(csr), "fields": fields,
                      "storage_bytes": {"indptr": operator.indptr.nbytes, "indices": operator.indices.nbytes,
                                        "values": operator.data.nbytes, "dense": dense.nbytes},
                      "index_widths_bytes": [operator.indptr.itemsize, operator.indices.itemsize],
                      "build_ns": {"csr": csr_build, "dense_from_csr": dense_build}})
    return {"schema": "ASC-SPARSE-STENCIL-1", "status": "PASS", "numpy": np.__version__, "scipy": scipy.__version__,
            "scope": "FIXED_DIMENSIONLESS_OPERATOR", "physical": "NOT_APPLICABLE",
            "empirical": "NOT_APPLICABLE", "cases": cases}


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":"), allow_nan=False))
