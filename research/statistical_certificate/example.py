"""Analytic separation controls. No producer, invocation receipt or numerical tolerance."""
from fractions import Fraction as F
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import certificate as c


def root(exponent):
    names = list("ABCDE")
    zero = "0000000000000000"
    one = "3ff0000000000000"
    r = {0: one, 1022: "7fd0000000000000"}[exponent]
    g = [[v if j == i else zero for j in range(5)] for i, v in enumerate([one, one, r, one, one])]
    parent = dict(coordinates=names, units="1", df=3, family="STUDENT_T",
                  location=[zero]*5, scatter=g)
    return dict(schema="ASC-LARGE-REQUEST-1", parent=parent,
                observations=[dict(coordinate="A", value="4010000000000000"),
                              dict(coordinate="B", value=zero)])


def proof():
    cases = []
    for exponent in (0, 1022):
        law = root(exponent)
        p = c.project(law)
        pins, excluded, a, b = p[:4]
        c.require(not excluded and a == [[1,0],[0,1]] and b == [[4,0,0,0],[0,0,0,0]], "PROJECTION")
        stage, target, x = c.derive(law, p)
        c.require(c.trans(x) == b and target["delta"] == ["0x10","0x1"], "INNOVATION")
        e = target["exact"]
        r = 2**exponent
        c.require(e["df"] == 5 and e["coordinates"] == list("CDE"), "CHILD")
        c.same(e["schur"][0][0], c.rational(F(r)), "SCHUR")
        c.same(e["scatter"][0][0], c.rational(F(19*r,5)), "SCATTER")
        c.same(e["covariance"][0][0], c.rational(F(19*r,3)), "COVARIANCE")
        beta = c.exact("3ffaaaaaaaaaaaab")  # nearest binary64 value to 5/3
        stored = "7fee666666666666" if exponent else "400e666666666666"
        c.require(c._word(F(19*r,5)) == stored and c._word(F(5,3)) == "3ffaaaaaaaaaaaab", "WORDS")
        midpoint = 2**1024 - 2**970
        c.require(max(3*r,F(19*r,5)) < midpoint, "EARLY_OVERFLOW")
        for variance in (F(19*r,3), beta*c.exact(stored)):
            c.require((variance >= midpoint) == (exponent == 1022), "MIDPOINT")
        c.require(stage == ("terminal_covariance" if exponent else "OK"), "STAGE")
        if not exponent:
            c.same(target["words"]["covariance"][0][0], "4019555555555555", "STORED")
        cases.append(dict(exponent=exponent, stage=stage, root=pins["root"],
                          system=pins["system"], binding=c._proof(a,b,pins)[3],
                          third_scatter_word=stored))
    c.require(cases[0]["system"] == cases[1]["system"] and cases[0]["binding"] == cases[1]["binding"]
              and cases[0]["root"] != cases[1]["root"], "TWO_ROOTS")
    return cases


if __name__ == "__main__":
    print(json.dumps(proof(), indent=2, sort_keys=True))

