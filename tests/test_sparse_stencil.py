"""Portable falsification tests for the fixed three-point CSR mathematical receipt."""
import unittest

from asc.numerical_arrays import array, binding
from tools.verify_sparse_stencil import MAX_REPORT_BYTES, decode_report, verify


def fixture():
    cases = []
    for n in (8, 32, 64):
        columns = [j for i in range(n) for j in range(n) if abs(i-j) <= 1]
        csr = {"row_ptr": [0, *[3*i-1 for i in range(1,n)], 3*n-2], "column": columns,
               "values": [float(2 if i == j else -1) for i in range(n) for j in range(n) if abs(i-j) <= 1],
               "shape": [n,n], "axes": ["equation","space"], "units": "1", "dtype": "float64", "index_base": 0}
        sign = [-1 if i % 2 == 0 else 1 for i in range(n)]
        data = [("parabola", [i*(n+1-i) for i in range(1,n+1)], [2]*n),
                ("alternating", sign, [s*(3 if i in (0,n-1) else 4) for i,s in enumerate(sign)]),
                ("constant", [1]*n, [1]+[0]*(n-2)+[1])]
        fields = [{"field": name, "input": array([n], ["space"], x), "result": array([n], ["equation"], y),
                   "matvec_ns": {"csr": [1]*5, "dense": [1]*5}} for name, x, y in data]
        cases.append({"n": n, "csr": csr, "csr_sha256": binding(csr), "index_widths_bytes": [4,4],
                      "storage_bytes": {"indptr": 4*(n+1), "indices": 4*(3*n-2), "values": 8*(3*n-2),
                                        "dense": 8*n*n}, "build_ns": {"csr": 1, "dense_from_csr": 1},
                      "fields": fields})
    return {"schema": "ASC-SPARSE-STENCIL-1", "numpy": "2.5.5", "scipy": "1.18.1",
            "status": "PASS", "scope": "FIXED_DIMENSIONLESS_OPERATOR", "physical": "NOT_APPLICABLE",
            "empirical": "NOT_APPLICABLE", "cases": cases}


class SparseStencilTests(unittest.TestCase):
    def test_manufactured_endpoints_and_storage(self):
        r = fixture()
        self.assertEqual(verify(r)["products"], 9)
        c = r["cases"][0]
        c["fields"][2]["result"]["values"][-1] = 0.
        with self.assertRaisesRegex(ValueError, "integer stencil"):
            verify(r)

    def test_altered_csr_even_with_new_digest(self):
        r = fixture()
        c = r["cases"][1]
        for key, index, delta in (("row_ptr", 2, 1), ("column", -1, -1), ("values", 0, -1.0)):
            with self.subTest(key=key):
                c["csr"][key][index] += delta
                c["csr_sha256"] = binding(c["csr"])
                with self.assertRaisesRegex(ValueError, "CSR"):
                    verify(r)
                c["csr"][key][index] -= delta

    def test_accounting_and_timing_type_errors(self):
        r = fixture()
        case = r["cases"][2]
        case["storage_bytes"]["indices"] += 4
        with self.assertRaisesRegex(ValueError, "buffer"):
            verify(r)
        case["storage_bytes"]["indices"] -= 4
        case["fields"][1]["matvec_ns"]["csr"][2] = True
        with self.assertRaisesRegex(ValueError, "timing"):
            verify(r)

    def test_unknown_claims_and_lossy_json_rejected(self):
        for prefix in ("report", "case", "field"):
            r = fixture()
            c = r["cases"][0]
            record = {"report": r, "case": c, "field": c["fields"][0]}[prefix]
            record["production_admitted"] = True
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                verify(r)
        for invalid in (b'{"index":{"base":0,"base":1}}', b'{"data":Infinity}', b' '* (MAX_REPORT_BYTES+1)):
            with self.assertRaises(ValueError):
                decode_report(invalid)
