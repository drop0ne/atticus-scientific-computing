"""Fixed benchmark identities, real result dependencies and independent rejection controls."""
from copy import deepcopy
from fractions import Fraction
import unittest

from asc.contracts import ContractError
from asc.dev_arithmetic import OutputLimitError
from asc.local import make_request
from asc.local_kernel import compute, decode_local
from tools import research_reuse_cases as cases


class ReuseCaseTests(unittest.TestCase):
    def test_all_baselines_literals_and_real_local_kernels_agree(self):
        for name in cases.WORKFLOWS:
            codes = []

            def call(capability, arguments, revision="1"):
                request = decode_local(make_request(capability, arguments, capability_revision=revision,
                                                    request_id="reuse-case-test"))
                try:
                    return compute(request)
                except OutputLimitError:
                    codes.append("OUTPUT_LIMIT_EXCEEDED")
                except ContractError:
                    codes.append("INVALID_OPERATION")
                return None

            with self.subTest(name=name):
                observed = cases.run_workflow(name, call)
                self.assertEqual(observed, cases.expected(name))
                self.assertEqual(cases.reference(name), observed)
                self.assertTrue(cases.verify_workflow(name, observed))
                self.assertEqual(codes, [cases.REJECTIONS[name]] if name in cases.REJECTIONS else [])

    def test_chains_forward_actual_results_to_each_dependent_call(self):
        for name, ids, slots in (
            ("polynomial_roundtrip", ("polynomial.differentiate", "polynomial.integrate"), ("a",)),
            ("scalar_chain", ("integer.gcd", "rational.multiply", "rational.add", "rational.divide"), ("a", "a", "a")),
            ("scalar_zero_divisor", ("rational.add", "rational.divide"), ("b",)),
        ):
            visited, sent = [], []
            def call(capability, arguments):
                index = len(visited)
                if index:
                    self.assertIs(arguments[slots[index - 1]], sent[-1])
                visited.append(capability)
                sent.append(object())
                return sent[-1]
            with self.subTest(name=name):
                self.assertIs(cases.run_workflow(name, call), sent[-1])
                self.assertEqual(visited, ["math." + capability for capability in ids])
                with self.assertRaises(ValueError):
                    cases.run_workflow(name, lambda *_: None)

    def test_affine_certificate_requires_all_directions_and_canonical_free_coordinates(self):
        reference = cases.expected("affine_system")
        alternatives = []
        for field, value in (("rank", 1), ("rank", True), ("augmented_rank", 3), ("free_columns", [True, 3]),
                             ("free_columns", [0, 2]), ("classification", "UNIQUE"), ("particular", None)):
            modified = deepcopy(reference)
            modified[field] = value
            alternatives.append(modified)
        for basis in ([], reference["nullspace_basis"][:1], reference["nullspace_basis"][::-1],
                      [reference["nullspace_basis"][0]] * 2):
            alternatives.append(dict(reference, nullspace_basis=basis))
        modified = deepcopy(reference)
        modified["particular"]["values"][0][0]["numerator"] = "7"
        alternatives.append(modified)
        modified = deepcopy(reference)
        modified["nullspace_basis"][0]["values"][0][0]["numerator"] = "-1"
        alternatives.append(modified)
        self.assertTrue(all(not cases.verify_workflow("affine_system", x) for x in alternatives))
        self.assertFalse(cases.verify_workflow("inconsistent_system", reference))
        self.assertFalse(cases.verify_workflow("affine_system", cases.expected("inconsistent_system")))

    def test_comparison_cases_require_normalization_null_witness_and_reduced_scalar(self):
        expected = cases.expected("inconsistent_system_v2")
        for vector in ((-2, -1, 0), (-4, -2, 2), (0, 0, 0), (-2, -1), (-2, -1, 1, 0)):
            with self.subTest(vector=vector):
                altered = dict(expected, inconsistency_witness=cases._column(vector))
                self.assertFalse(cases.verify_workflow("inconsistent_system_v2", altered))
        for witness in (None, cases._integer(1), cases._matrix([[-2, -1, 1]])):
            self.assertFalse(cases.verify_workflow("inconsistent_system_v2", dict(expected, inconsistency_witness=witness)))
        self.assertFalse(cases.verify_workflow("inconsistent_system_v2", cases.expected("inconsistent_system")))
        self.assertFalse(cases.verify_workflow("inconsistent_system", expected))
        consistent = cases.expected("affine_system_v2")
        self.assertFalse(cases.verify_workflow("affine_system_v2", dict(consistent, inconsistency_witness=cases._column((0, 0, 0)))))
        self.assertTrue(cases.verify_workflow("affine_system_v2", consistent))
        for value in (None, cases._rational("1/32"), cases._integer(1),
                      {"type": "rational", "numerator": "2", "denominator": "66"}):
            self.assertFalse(cases.verify_workflow("definite_degree_32", value))

    def test_normalized_polynomial_rejects_spurious_constant_or_perturbed_high_coefficient(self):
        for index, value in ((0, 1), (4, 1)):
            modified = cases.expected("polynomial_roundtrip")
            modified["coefficients"][index] = cases._rational(value)
            self.assertFalse(cases.verify_workflow("polynomial_roundtrip", modified))
        for malformed in (None, {}, {"type": "integer", "value": "0"},
                          {"type": "rational", "numerator": "14", "denominator": "30"}):
            self.assertFalse(cases.verify_workflow("scalar_chain", malformed))
        self.assertFalse(cases.verify_workflow("scalar_zero_divisor", cases._rational(0)))
        self.assertFalse(cases.verify_workflow("polynomial_degree_limit", cases._poly([0])))

    def test_fixture_outputs_are_fresh_and_unknown_workflows_are_refused(self):
        a = cases.expected("affine_system")
        a["nullspace_basis"].clear()
        self.assertEqual(len(cases.expected("affine_system")["nullspace_basis"]), 2)
        for function, args in ((cases.expected, ()), (cases.reference, ()),
                               (cases.verify_workflow, (None,)), (cases.run_workflow, (None,))):
            with self.assertRaises(ValueError):
                function("unknown", *args)
        self.assertEqual(cases._row_rank(((0, 0), (0, 0))), 0)
        self.assertEqual(cases._row_rank(((0, 1), (1, 0), (Fraction(1, 7), 1))), 2)
