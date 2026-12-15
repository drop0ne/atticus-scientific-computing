"""Run directly with python -I -B -S. Only trusted, synthetic examples."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import certificate as c
import example


class WitnessControls(unittest.TestCase):
    def test_separation(self):
        self.assertEqual([x["stage"] for x in example.proof()], ["OK", "terminal_covariance"])

    def test_signed_zero(self):
        a, b = example.root(0), example.root(0)
        b["observations"][1]["value"] = "8000000000000000"
        s, t = c.project(a)[0], c.project(b)[0]
        self.assertEqual(s["system"], t["system"])
        self.assertNotEqual(s["request"], t["request"])
        self.assertNotEqual(s["schedule"], t["schedule"])

    def test_order(self):
        a, b = example.root(0), example.root(0)
        b["observations"].reverse()
        self.assertEqual(c.derive(a,c.project(a))[1]["words"], c.derive(b,c.project(b))[1]["words"])
        self.assertNotEqual(c.project(a)[0]["system"], c.project(b)[0]["system"])
        self.assertNotEqual(c.project(a)[0]["schedule"], c.project(b)[0]["schedule"])

    def test_domain(self):
        for key, value, reason in [
            ("df", True, "FAMILY"), ("coordinates", list("AABCD"), "COORDINATES"),
            ("coordinates", list("ABCDEFG"), "DIMENSION"), ("units", "K", "COORDINATES"),
            ("location", ["7ff0000000000000"]*5, "WORD")
        ]:
            law = example.root(0)
            law["parent"][key] = value
            with self.assertRaisesRegex(c.Refusal, "^"+reason+"$"):
                c.project(law)

    def test_counterfeit(self):
        with self.assertRaisesRegex(c.Refusal, "^REGISTRY$"):
            c.observe(example.root(0), {}, {}, enrollment={}, book={i:["0"*64, "1"*64] for i in range(386)})
        with self.assertRaisesRegex(c.Refusal, "^FRAME$"):
            c.verify(b"a"*4097)


if __name__ == "__main__":
    unittest.main()

