"""Verify the fixed CSR structure, integer finite differences and measured storage accounting."""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.numerical_arrays import binding, unpack


def require(condition, label):
    if not condition:
        raise ValueError(label)


def duration(v):
    return type(v) is int and v > 0


def verify(report):
    """Reconstruct every expected coefficient and certify the returned dimensionless vectors."""
    require(report["status"] == "PASS" and report["schema"] == "ASC-SPARSE-STENCIL-1" and report["scope"] == "FIXED_DIMENSIONLESS_OPERATOR"
            and report["physical"] == "NOT_APPLICABLE" and (report["numpy"], report["scipy"]) == ("2.5.5", "1.18.1"),
            "scope or backend mismatch")
    require([case["n"] for case in report["cases"]] == [8, 32, 64], "case set")
    for case in report["cases"]:
        n, csr = case["n"], case["csr"]
        indices, values, offsets = [], [], [0]
        for i in range(n):
            for j in range(max(0, i-1), min(n, i+2)):
                indices.append(j)
                values.append(2.0 if i == j else -1.0)
            offsets.append(len(indices))
        expected = {"shape": [n, n], "axes": ["equation", "space"], "values": values, "row_ptr": offsets,
                    "column": indices, "units": "1", "dtype": "float64", "index_base": 0}
        require(binding(csr) == binding(expected) == case["csr_sha256"], "CSR indices or data")
        widths = case["index_widths_bytes"]
        require(len(widths) == 2 and all(type(w) is int and w in (4, 8) for w in widths), "index width")
        nz = 3*n - 2
        sizes = {"indptr": (n+1)*widths[0], "indices": nz*widths[1], "values": nz*8, "dense": n*n*8}
        require(binding(sizes) == binding(case["storage_bytes"]), "array buffer sizes")
        require(set(case["build_ns"]) == {"csr", "dense_from_csr"} and
                all(map(duration, case["build_ns"].values())), "setup timing")
        require([f["field"] for f in case["fields"]] == ["parabola", "alternating", "constant"], "fields")
        for field in case["fields"]:
            name = field["field"]
            shape, x = unpack(field["input"], ["space"])
            yshape, y = unpack(field["result"], ["equation"])
            rows = range(1, n+1)
            source = {"parabola": [i*(n+1-i) for i in rows],
                      "alternating": [(-1)**i for i in rows], "constant": [1]*n}[name]
            require(shape == yshape == [n] and x == source, "fixed input")
            padded = [0, *source, 0]
            independent = [2*padded[i] - padded[i-1] - padded[i+1] for i in rows]
            require(y == independent and (name != "parabola" or y == [2]*n), "integer stencil")
            timings = field["matvec_ns"]
            require(set(timings) == {"csr", "dense"} and all(
                type(v) is list and len(v) == 5 and all(map(duration, v)) for v in timings.values()),
                "matvec timing")
    return {"status": "VERIFIED", "products": 9, "execution_authenticity": "UNKNOWN"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.report.stat().st_size > 256 * 1024:
        raise SystemExit("oversized sparse report")
    print(json.dumps(verify(json.loads(args.report.read_bytes())), sort_keys=True))
