"""Zero-key noncandidate controls for replay, strict parsing, family order and guardrails."""
import copy
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asc.numerical_arrays import binding
from asc.registered_results import canonical, checked_json, decode_result
from asc.statistical_arrays import statistical_array
from tools.verify_statistical_foundations import philox_block
from tools.verify_student_t_copula import (
    FIXTURE, REGISTERED, _dkw, _evaluate_family, _observed, _ordering, _region, _scalar_pair,
    _verified_rows, _word_state, verify_study,
)


def _zero_key_control():
    """Build synthetic parser inputs with each key word zero outside the registered family."""
    spec = checked_json(FIXTURE, 5718, REGISTERED)
    op = "tcopula_positive_1"
    case, stream = spec["operations"][op], spec["stream"]
    case["key_high"] = stream["root_seed"] = 0
    words = [math.ldexp(w >> 11, -53) for ctr in range(1, 289) for w in philox_block(ctr, 0, 0)]
    raw = [words[i:i+3] for i in range(0, len(words), 3)]
    pairs = [list(_scalar_pair(r, case["rho"])) for r in raw]
    chunks = []
    for start in range(0, 384, 64):
        part = {"first_draw": case["row_offset"] + start}
        for key, width, data in (("source_uniforms", 3, raw), ("marginals", 2, pairs)):
            part[key] = statistical_array([64, width], ["draw", "variable"],
                                         [v for row in data[start:start + 64] for v in row])
        chunks.append({**part, "sha256": binding(part)})
    suffix = binding([raw[193:], pairs[193:]])
    report = {"schema": "ASC-STUDENT-T-COPULA-RESULT-1", "status": "PASS", "operation": op,
              "fixture_sha256": REGISTERED, "scope": spec["scope"], "empirical_validation": "NOT_APPLICABLE",
              "production_enabled": False, "df": 2, **case, "stream": stream,
              "source_ids": ["U", "V", "W"], "variable_ids": ["X", "Y"], "restart_verified": True,
              "initial": _word_state(0, 0, 0), "checkpoint": _word_state(579, 0, 0),
              "final": _word_state(1152, 0, 0), "restored_final": _word_state(1152, 0, 0),
              "chunks": chunks, "restart_suffix_sha256": suffix, "restored_suffix_sha256": suffix,
              "observed": _observed(pairs, spec["threshold_guard_probability"])}
    return spec, op, report


class StudentTTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec, cls.op, cls.example = _zero_key_control()

    def test_zero_key_and_word_boundaries(self):
        self.assertEqual(len(_verified_rows(self.example, self.op, self.spec)), 384)
        for n, block, pos in ((0,0,4), (1,1,1), (2,1,2), (3,1,3), (4,1,4), (5,2,1),
                              (579,145,3), (1152,288,4)):
            state = _word_state(n, 0, 0)
            self.assertEqual(state["buffer_pos"], pos)
            self.assertEqual(state["state"]["counter"], [block, 0, 0, 0])

    def test_reject_self_consistently_rehashed_altered_arrays(self):
        for defect in ("raw", "reorder", "shuffle", "scale", "df", "sign", "support", "unit"):
            r = copy.deepcopy(self.example)
            ch = r["chunks"][0]
            uvw, xy = ch["source_uniforms"]["values"], ch["marginals"]["values"]
            if defect == "raw":
                uvw[0] = math.nextafter(uvw[0], 1)
            elif defect == "reorder":
                uvw[:6] = uvw[3:6] + uvw[:3]
                xy[:4] = xy[2:4] + xy[:2]
            elif defect == "shuffle":
                xy[1::2] = reversed(xy[1::2])
            elif defect == "scale":
                xy[1] = _scalar_pair([uvw[0], uvw[1], uvw[5]], r["rho"])[1]
            elif defect == "df":
                # F4(t) = I_x(2,1/2)/2 on the lower tail, not the registered t2 law.
                z = math.sqrt(-2*math.log1p(-uvw[0]))*math.cos(math.tau*uvw[1])/math.sqrt(-math.log1p(-uvw[2]))
                h = z / math.hypot(z, 2.0)
                xy[0] = 3*h - h**3
            elif defect == "sign":
                xy[1] = _scalar_pair(uvw[:3], -r["rho"])[1]
            elif defect == "support":
                xy[0] = 3.0
            else:
                ch["marginals"]["units"] = "m"
            ch["sha256"] = binding({k:v for k,v in ch.items() if k != "sha256"})
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                _verified_rows(r, self.op, self.spec)

    def test_restart_and_result_integrity(self):
        for name, replacement in (
                ("checkpoint", _word_state(580, 0, 0)), ("restored_final", _word_state(1151, 0, 0)),
                ("restart_suffix_sha256", "0"*64), ("restored_suffix_sha256", "0"*64),
                ("restart_verified", False), ("restart_verified", 1), ("df", 4), ("rho", 0),
                ("status", "PLANNING_LAYOUT_ONLY"), ("production_enabled", True),
                ("chunks", self.example["chunks"][:-1]), ("chunks", self.example["chunks"][::-1]),
                ("chunks", [self.example["chunks"][0]] * 6)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _verified_rows({**self.example, name: replacement}, self.op, self.spec)
        for forged in ({"latent_variance": 2.0}, {"independent": True}, {"empirical_validation":"PASS"}):
            with self.assertRaises(ValueError):
                _verified_rows({**self.example, **forged}, self.op, self.spec)

    def test_parse_raw_canonical_only(self):
        large_key = 0x4153435400000001
        self.assertEqual(decode_result(canonical({"k": large_key}), 60)["k"], large_key)
        for raw in (b'{"x":true,"x":1}', b'{ "x":1}', b'{"x":-0.0}', b'{"x":NaN}',
                    b'{"x":-0}', b'{"x":1e309}', b'{"x":18446744073709551616}', b'{}\n'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode_result(raw, 60)
        with self.assertRaises(ValueError):
            decode_result(canonical(self.example), 500)

    def test_registration_and_source_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            altered = Path(tmp) / "fixture.json"
            raw = FIXTURE.read_bytes()
            altered.write_bytes(raw.replace(b"20261208", b"20261209"))
            with self.assertRaisesRegex(ValueError, "Input byte identity"):
                checked_json(altered, len(raw), REGISTERED)
            altered.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "Input byte identity"):
                checked_json(altered, len(raw), REGISTERED)
        for name, value in (("fixture_sha256", "0"*64), ("key_high", 1), ("row_offset", 0),
                            ("source_ids", ["U", "W", "V"]), ("rho", 0.75 + 1e-15)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _verified_rows({**self.example, name: value}, self.op, self.spec)

    def test_zero_key_actual_worker_restore_and_byte_comparison(self):
        try:
            from trials import student_t_copula as producer
        except ModuleNotFoundError as exc:
            if exc.name not in ("numpy", "scipy"):
                raise
            self.skipTest("Native numerical wheels unavailable")
        # Both loaders return a test-only registration with zero low/high key; the real
        # producer and independent verifier execute without evaluating a registered stream.
        with patch.object(producer, "checked_json", return_value=self.spec), patch(
                "tools.verify_student_t_copula.checked_json", return_value=self.spec):
            report = producer.run(self.op)
            self.assertIs(report["restart_verified"], True)
            generator_calls = 0
            transform = producer._transform

            def corrupt_restored(raw, rho):
                nonlocal generator_calls
                generator_calls += 1
                values = transform(raw, rho)
                if generator_calls == 3:
                    values[0, 1] = math.nextafter(values[0, 1], 0)
                return values

            with patch.object(producer, "_transform", side_effect=corrupt_restored), self.assertRaisesRegex(
                    ValueError, "Actual Student-t restart differs"):
                producer.run(self.op)

    def test_guard_tie_zero_and_nonfinite_scale(self):
        for w in (0, 1, math.nan):
            with self.assertRaises(ValueError):
                _scalar_pair((0.5, 0.6, w), .75)
        for q in (.1, .5, .9):
            with self.assertRaises(ValueError):
                _region([4*q-2, 2.0], 1e-11)
        with self.assertRaises(ValueError):
            _ordering([0., 1.], [0., 2.])

    def test_all_dispositions_and_counterfactual_nonrejection(self):
        # Deterministic artificial observations, with no observations in either joint tail.
        fixture = [[-0.4 + i*1e-5, 0.3 + i*1e-5] for i in range(2304)]
        result = _evaluate_family([fixture, fixture, fixture], self.spec)
        self.assertEqual(result["status"], "FAIL_OR_INCONCLUSIVE")
        self.assertEqual(len(result["checks"]), 25)
        self.assertEqual(result["checks"][-1], {"rho": 0, "test": "reject_gaussian_independence_counterfactual",
                                               "observed": 0, "minimum": 71, "pass": False})
        for i, ref in enumerate(self.spec["reference_cases"]):
            checks = {r["test"]: r for r in result["checks"][8*i:8*(i+1)]}
            self.assertEqual(set(checks), {"DKW_X","DKW_Y",*ref["accept_counts"]})
            for name, (lo, hi) in ref["accept_counts"].items():
                self.assertEqual(checks[name]["bounds"], [lo, hi])
                self.assertEqual(checks[name]["pass"], lo <= checks[name]["observed"] <= hi)

    def test_dkw_and_exact_family_inventory(self):
        self.assertAlmostEqual(_dkw([(i + .5)/2304 for i in range(2304)]), .5/2304)
        names = list(self.spec["operations"])
        for bad in (names[:-1], names + ["extra"], list(reversed(names))):
            with self.assertRaisesRegex(ValueError, "Incomplete or unordered"):
                verify_study(dict.fromkeys(bad))
