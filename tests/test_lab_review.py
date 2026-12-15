"""Local supervisor controls only. Synthetic records carry no authority."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import asc_lab as lab


def example():
    return [dict(case=case,expected=verdict,observed=verdict,proof="0"*64)
            for case,verdict in lab.TRIALS["r45"].items()]


def canonical(rows):
    return (json.dumps(rows,sort_keys=True,separators=(",",":"))+"\n").encode()


class ReviewControls(unittest.TestCase):
    def test_case_mutations(self):
        data=example()
        self.assertEqual(lab.cases_from("r45",canonical(data)),data)
        for bad in (data[::-1],data[:1],data+[data[0]],data[:2]+[data[1]],
                    [dict(data[0],observed="OTHER"),*data[1:]],
                    [dict(data[0],extra="private"),*data[1:]]):
            with self.assertRaises(ValueError):
                lab.cases_from("r45",canonical(bad))

    def test_proof_and_scope(self):
        data=example()
        data[0]["proof"]="not a digest"
        for raw in (canonical(data),canonical(example())+b" ",canonical([])):
            with self.assertRaises(ValueError):
                lab.cases_from("r45",raw)
        with self.assertRaises(ValueError):
            lab.cases_from("batch",canonical(example()))

    def test_closed_profile(self):
        for profile in lab.TRIALS:
            step=lab.commands(profile,lab.BASE)[0]
            self.assertEqual(step["command"][1:6],["-B","-I","-S","tools/lab_math.py",profile])
            self.assertEqual(step["expected_exit"],0)
        with self.assertRaises(ValueError):
            lab.commands("other",lab.BASE)

    def test_no_automatic_boot(self):
        plan=dict(profile="sdk",environment=dict(os="debian",release="13",architecture="x86_64",
                  isolation="USER_NAMESPACE_SHARED_KERNEL",revision=lab.BASE,kernel="synthetic"))
        for flags in ([False]*5,[True]*4,[True]*5,[]):
            with self.assertRaises(ValueError):
                lab.boot_witness(plan,dict(status="PASS"),"0"*64,flags)
        plan["environment"]["isolation"]="UNKNOWN"
        with self.assertRaises(ValueError):
            lab.boot_witness(plan,dict(status="PASS"),"0"*64,[True,True,True,False,True])

    def test_signed_source(self):
        for raw in ("X"*64,"0"*65,"0"*63,"0"*64+"\n",None):
            with self.assertRaises(ValueError):
                lab.digest_value(raw)

    def test_integer_types(self):
        for x in (True,None,"1",-1,2**64,1.0):
            with self.assertRaises(ValueError):
                lab.integer(x)
        for x in (True,-1,float("inf"),float("nan"),"0"):
            with self.assertRaises(ValueError):
                lab.measured(x)

    def test_sdk_binding(self):
        fake={"id":"other","revision":"1","request":"private","expected":{}}
        for count in (0,20,21,22):
            with self.assertRaises(ValueError):
                lab.contracts({"smoke":{"cases":[fake]*count}})

    def test_cleanup_required(self):
        with self.assertRaises(ValueError):
            lab.review(Path("."),dict(profile="sdk"),dict(status="PASS",clean=False),"a"*64)

    def test_no_unapproved_guide(self):
        with patch.object(lab.sys,"stdin",SimpleNamespace(isatty=lambda:False)), \
                patch.object(lab,"execute",side_effect=AssertionError):
            for profile in ("sdk",lab.NET):
                with self.assertRaises(ValueError):
                    lab.guided(SimpleNamespace(profile=profile))

    def test_fixed_lifecycle(self):
        for key in ("dev_worker","exact_factor"):
            with self.assertRaises(ValueError):
                lab.regression_results(key,b"test_something (test_something.example) ... ok\n")
