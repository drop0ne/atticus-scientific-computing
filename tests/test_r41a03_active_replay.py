"""Exercise the active replay with only the shared contract and data codecs importable."""
from itertools import permutations, product
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ActiveEllipticalReplay(unittest.TestCase):
    def test_factor_reconstructs_registered_signed_permutations(self):
        from tools.verify_elliptical_conditioning import _reference_lower, _spec

        for name, case in _spec()["cases"].items():
            original = case["scatter"]
            n = len(original)
            for order in permutations(range(n)):
                for signs in product((-1, 1), repeat=n):
                    with self.subTest(law=name, order=order, signs=signs):
                        matrix = [[signs[i] * signs[j] * original[a][b] for j, b in enumerate(order)]
                                  for i, a in enumerate(order)]
                        lower = _reference_lower(matrix)
                        for i in range(n):
                            self.assertGreater(lower[i][i], 0)
                            self.assertTrue(all(x == 0 for x in lower[i][i + 1:]))
                            for j in range(n):
                                gram = math.fsum(x * y for x, y in zip(lower[i], lower[j], strict=True))
                                self.assertTrue(math.isclose(gram, matrix[i][j], rel_tol=2e-15, abs_tol=0))

    def test_independent_imports_during_replay(self):
        child = subprocess.run([sys.executable, "-I", "-S", "-B", str(Path(__file__).resolve()), "--guarded-replay"],
                               capture_output=True, text=True, check=False)
        self.assertEqual(child.returncode, 0, child.stderr)


def guarded_replay():
    permitted = {"asc.contracts", "asc.numerical_arrays", "asc.registered_results", "asc.statistical_arrays"}

    class ImportGuard:
        def find_spec(self, fullname, path, target=None):
            if fullname.startswith("asc.") and fullname not in permitted:
                raise ImportError("Forbidden ASC mathematical import: " + fullname)

    sys.path.insert(0, str(ROOT))
    sys.meta_path.insert(0, ImportGuard())
    from tools.verify_elliptical_conditioning import VERIFIER, _rows, _signed_permutations, _spec

    spec = _spec()
    with (ROOT / "evidence/reusable_components_001/elliptic_t6_0.json").open(encoding="ascii") as f:
        report = json.load(f)["result"]
    rows = _rows(report, "elliptic_t6_0", spec)
    test = unittest.TestCase()
    test.assertEqual(len(rows), spec["stream"]["rows_per_shard"])
    invariants = _signed_permutations(rows, spec["cases"]["t6"], spec["tolerances"]["sample_absolute"])
    test.assertEqual(invariants["radius_comparisons"], 384)
    test.assertEqual(VERIFIER, "ASC-ELLIPTICAL-REPLAY-R41A03-1")


if __name__ == "__main__":
    if sys.argv[1:] == ["--guarded-replay"]:
        guarded_replay()
    else:
        unittest.main()
