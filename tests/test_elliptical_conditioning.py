"""Exact-law controls and deliberately isolated zero-key generator/replay tests."""
import copy
from itertools import permutations, product
import math
import unittest
from unittest.mock import patch

from asc.elliptical import classify_scatter, condition, condition_law, covariance, factor_scatter, make_law, stream_descriptor
from asc.numerical_arrays import binding
from tools.verify_elliptical_conditioning import _cdf, _radial_cdf, _rows, _signed_permutations, _spec, verify_study


class EllipticalContracts(unittest.TestCase):
    def test_matrix_domains_and_covariance(self):
        self.assertEqual(classify_scatter([[1,1],[1,1]],correlation=True),"PSD_SINGULAR")
        self.assertEqual(classify_scatter([[1,2],[2,1]]),"INDEFINITE")
        for bad in ([[1,1],[1,1]],[[1,2],[2,1]],[[1,0],[1,1]],[[1,0.]],[[True]],[[math.inf]]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                factor_scatter(bad)
        with self.assertRaises(ValueError):
            classify_scatter([[2]], correlation=True)
        self.assertIsNone(covariance([[1]],2))
        self.assertEqual(covariance([[1]],6),[[1.5]])
        with self.assertRaises(ValueError):
            condition([0.,0.], [[0.,0.],[0.,1.]], 6, 0, 2.)

    def test_exact_conditions_and_coordinate_changes(self):
        spec=_spec(); R=spec["base"]["scatter"]
        for df,name in ((None,"g_cond"),(6,"t_cond")):
            ref=spec["cases"][name]
            baseline=condition([0]*3, R, df, 1, 2)
            for key in ("location","scatter","df","covariance"):
                self.assertEqual(baseline[key], ref[key])
            for order in permutations(range(3)):
                for signs in product((-1,1), repeat=3):
                    j=order.index(1)
                    mat=[[signs[i]*signs[k]*R[a][b] for k,b in enumerate(order)] for i,a in enumerate(order)]
                    result=condition([0]*3, mat, df, j, signs[j]*2)
                    keep=[i for i in range(3) if i!=j]
                    old=[baseline["remaining"].index(order[i]) for i in keep]
                    self.assertEqual(result["location"],[signs[i]*baseline["location"][k] for i,k in zip(keep,old)])
                    for field in ("scatter","covariance","schur"):
                        self.assertEqual(result[field],[[signs[i]*signs[j]*baseline[field][a][b] for j,b in zip(keep,old)]
                                                        for i,a in zip(keep,old)])

    def test_scalar_cdf_and_power_contract(self):
        spec=_spec()
        self.assertAlmostEqual(_cdf(0,6),.5)
        for df in (None,6,7):
            for x in (-1.5,0.,2.):
                self.assertAlmostEqual(_cdf(-x,df),1-_cdf(x,df))
        tests=0
        for case in spec["cases"].values():
            d=case["dimension"]
            r=case["binomial_regions"]
            tests+=d+len(r)+len(case["moments"])
            self.assertAlmostEqual(_radial_cdf(d,d,case["df"]),r["radial"]["ideal_probability"])
            self.assertAlmostEqual(2*_cdf(-spec["family"]["two_sided_tail_z"],case["df"]),r["tail_0"]["ideal_probability"])
            if d==3:
                self.assertAlmostEqual(r["orthant"]["ideal_probability"],1/6)
        self.assertEqual(tests,64)
        with self.assertRaises(ValueError):
            verify_study({})

    def test_named_law_and_synthetic_join(self):
        from tools.elliptical_synthetic_bridge import evaluate
        spec=_spec(); base=spec["base"]
        law=make_law(base["indices"],base["location"],base["scatter"],6)
        conditional=condition_law(law,"X2",2.)
        self.assertEqual(conditional["coordinates"],["X1","X3"])
        self.assertEqual(conditional["df"],7)
        self.assertEqual(conditional["conditioning"]["coordinate"],"X2")
        with self.assertRaises(ValueError):
            condition_law({**law,"covariance":law["scatter"]},"X2",2.)
        with self.assertRaises(ValueError):
            stream_descriptor(0,0,193,48,97,6)
        inputs=[[0.3*i-1.2,-0.2*i+1.,0.1*i] for i in range(10)]
        with self.assertRaises(ValueError):
            evaluate({"operation":"elliptic_t6_0","scope":"TEST_INPUT"})
        self.assertEqual(_signed_permutations(inputs,spec["cases"]["t6"],3e-12)["radius_comparisons"],384)

    def test_zero_key_native_restore_and_falsifications(self):
        try:
            from trials import elliptical_conditioning as producer
        except ModuleNotFoundError as exc:
            if exc.name not in ("scipy","numpy"): raise
            self.skipTest("Pinned numerical libraries unavailable")
        spec=_spec()
        spec["stream"]["root_seed"]=0
        for name in spec["families_order"]:
            op=f"elliptic_{name}_0"
            spec["operations"][op]["high_key"]=0
            with patch.object(producer,"checked_json",return_value=spec), patch(
                    "tools.verify_elliptical_conditioning._spec",return_value=spec):
                result=producer.run(op)
                if name=="t6":
                    from tools.elliptical_synthetic_bridge import evaluate
                    checked=evaluate(result)
                    self.assertEqual(len(checked["events"]),8)
                    self.assertEqual(checked["shard_sha256"],binding(result))
                    self.assertTrue(checked["restart_verified"])
            self.assertTrue(result["restart_verified"])
            for field,bad in (("high_key",1),("restored_suffix_sha256","f"*64),("restored_final",result["checkpoint"]),
                              ("df",2),("covariance",[]),("chunks",result["chunks"][::-1]),("restart_verified",1)):
                with self.subTest(name=name,field=field),self.assertRaises(ValueError):
                    _rows({**result,field:bad},op,spec)
            for target in ("source_uniforms","samples"):
                altered=copy.deepcopy(result); c=altered["chunks"][0]
                v=c[target]["values"]; v[0],v[1]=v[1],v[0]
                c["sha256"]=binding({k:v for k,v in c.items() if k!="sha256"})
                with self.assertRaises(ValueError):
                    _rows(altered,op,spec)
