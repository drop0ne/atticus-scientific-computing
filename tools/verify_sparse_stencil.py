"""Verify the fixed CSR structure, integer finite differences and measured storage accounting."""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asc.contracts import unique_object
from asc.numerical_arrays import binding, unpack

MAX_REPORT_BYTES = 256 * 1024


def require(condition, label):
    if not condition:
        raise ValueError(label)


def duration(v):
    return type(v) is int and v > 0


def verify(report):
    """Reconstruct every expected coefficient and certify the returned dimensionless vectors."""
    require(type(report) is dict and set(report) == {"status", "schema", "scope", "physical", "empirical", "numpy", "scipy", "cases"},
            "report fields")
    require(report["status"] == "PASS" and report["schema"] == "ASC-SPARSE-STENCIL-1" and report["scope"] == "FIXED_DIMENSIONLESS_OPERATOR"
            and report["physical"] == report["empirical"] == "NOT_APPLICABLE" and (report["numpy"], report["scipy"]) == ("2.5.5", "1.18.1"),
            "scope or backend mismatch")
    require(type(report["cases"]) is list and len(report["cases"]) == 3, "case count")
    for expected_n, case in zip((8, 32, 64), report["cases"], strict=True):
        require(type(case) is dict and set(case) == {"n", "csr", "csr_sha256", "storage_bytes",
                "index_widths_bytes", "fields", "build_ns"}, "case fields")
        require(type(case["n"]) is int and case["n"] == expected_n, "case size")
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
        require(type(widths) is list and len(widths) == 2 and all(type(w) is int and w in (4, 8) for w in widths), "index width")
        nz = 3*n - 2
        sizes = {"indptr": (n+1)*widths[0], "indices": nz*widths[1], "values": nz*8, "dense": n*n*8}
        require(binding(sizes) == binding(case["storage_bytes"]), "array buffer sizes")
        require(type(case["build_ns"]) is dict and set(case["build_ns"]) == {"csr", "dense_from_csr"} and
                all(map(duration, case["build_ns"].values())), "setup timing")
        require(type(case["fields"]) is list and len(case["fields"]) == 3, "field count")
        for name, field in zip(("parabola", "alternating", "constant"), case["fields"], strict=True):
            require(type(field) is dict and set(field) == {"field", "input", "result", "matvec_ns"}
                    and field["field"] == name, "field record")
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
            require(type(timings) is dict and set(timings) == {"csr", "dense"} and all(
                type(v) is list and len(v) == 5 and all(map(duration, v)) for v in timings.values()),
                "matvec timing")
    return {"status": "VERIFIED", "products": 9, "execution_authenticity": "UNKNOWN"}


def decode_report(data):
    """Read bounded ASCII JSON with unique object keys and finite numeric literals."""
    def reject_constant(_):
        raise ValueError("nonfinite sparse report")
    require(type(data) is bytes and 0 < len(data) <= MAX_REPORT_BYTES, "sparse report size")
    return json.loads(data.decode("ascii"), object_pairs_hook=unique_object, parse_constant=reject_constant)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        with args.report.open("rb") as stream:
            result = verify(decode_report(stream.read(MAX_REPORT_BYTES+1)))
    except (ValueError, TypeError, KeyError, RecursionError, OSError) as exc:
        result = {"status": "FAIL", "reason": str(exc)[:160]}
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(int(result["status"] != "VERIFIED"))
