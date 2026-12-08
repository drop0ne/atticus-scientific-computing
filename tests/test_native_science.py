"""Regression checks for the native candidate's independent, synthetic protocol readback."""
import copy
import errno
import hashlib
import sys
import unittest

if sys.platform == "linux":
    from tools import run_native_science as profile


@unittest.skipUnless(sys.platform == "linux", "native Linux resource profile")
class NativeScienceTests(unittest.TestCase):
    def sample(self, role="traits"):
        # Unit fixture only. The separate Linux job collects original kernel observations.
        caps = profile.ceilings(role)
        result = {"fixture": "COMPLETE"}
        data = profile.canonical(result)
        binding = hashlib.sha256(profile.request(role)).hexdigest()
        blas = {"libscipy_openblas64_-0123.so": 1}
        return {"operation": role, "limits": caps, "request_sha256": binding, "bound_sha256": binding,
                "code": "OK", "rhs_observation": None, "ready": {"frame": "READY", "limits": {
                    k: [caps[k], caps[k]] for k in ("address_space", "cpu", "regular_file", "core")},
                    "controls": {"read_canary": True, "create_errno": errno.EPERM, "fork_errno": errno.EPERM,
                                 "ipv4_socket_errno": errno.EPERM, "ipv6_socket_errno": errno.EPERM,
                                 "Threads": 1, "Seccomp": 2, "NoNewPrivs": 1}, "versions": {"numpy": "2.5.5"},
                    "blas_threads": blas, "native_import_ns": 40, "bootstrap_ns": 50},
                "usage": {"process_group_absent": True, "pipes_closed": True, "sampled_peak_threads": 1,
                          "sampled_after_bind_peak_threads": 1, "wall_ns": 1000, "launch_to_checked_ready_ns": 100,
                          "exchange_ns": 880, "cleanup_ns": 20, "cpu_user_s": 0.01, "cpu_system_s": 0.02,
                          "peak_rss_bytes": 8388608, "stdout_bytes": 430, "stderr_bytes": 0, "exit": 0},
                "terminal": {"frame": "RESULT", "request_sha256": binding, "result_sha256": profile.digest(data),
                             "result_bytes": len(data), "result": result, "compute_verify_ns": 20,
                             "serialize_digest_ns": 10, "linux_threads": 1, "blas_threads": blas.copy()}}

    def test_fixed_binding_and_kernel_readback(self):
        case = self.sample()
        profile.check_case(case, "traits")
        for path, change in [(("ready", "controls", "ipv6_socket_errno"), 0),
                             (("ready", "limits", "cpu"), [9, 10]),
                             (("ready", "blas_threads", "libscipy_openblas64_-0123.so"), 2),
                             (("terminal", "request_sha256"), "0"*64),
                             (("terminal", "result_sha256"), "1"*64),
                             (("terminal", "result_bytes"), 0),
                             (("terminal", "result", "fixture"), "forged"),
                             (("usage", "process_group_absent"), False), (("usage", "exchange_ns"), 1)]:
            item = copy.deepcopy(case)
            container = item
            for key in path[:-1]:
                container = container[key]
            container[path[-1]] = change
            with self.subTest(path=path), self.assertRaises(ValueError):
                profile.check_case(item, "traits")

    def test_hosted_deadline_cannot_be_relabelled_as_cancellation(self):
        case = self.sample("wait")
        case.update(code="DEADLINE", terminal=None)
        case["usage"].update(exit=-9, wall_ns=1_500_000_120, exchange_ns=1_500_000_000)
        profile.check_case(case, "wait")
        case["usage"].update(wall_ns=1000, exchange_ns=880)
        with self.assertRaisesRegex(ValueError, "premature deadline"):
            profile.check_case(case, "wait")

    def test_malformed_and_oversized_request_fixtures(self):
        self.assertGreater(len(profile.request("oversized")), profile.REQUEST)
        with self.assertRaises(ValueError):
            profile.decode(profile.request("malformed"))
        with self.assertRaises(ValueError):
            profile.decode(b'{"schema":1,"schema":2}')
        self.assertNotIn(profile.decode(profile.request("unsupported"))["operation"], profile.OPERATIONS)

    def test_scientific_pipe_count_matches_actual_frames(self):
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "evidence/heat_rod_001/heat.json"
        receipt = json.loads(path.read_bytes())
        row = receipt["process"]
        profile.check_case(row, "heat", receipt["result"])
        row["usage"]["stdout_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "wire size"):
            profile.check_case(row, "heat", receipt["result"])

    def test_r38_selectors_require_the_new_envelope_and_reviewed_scipy(self):
        for role in ("copula_negative", "nonsep_space_1"):
            with self.subTest(role=role):
                with self.assertRaisesRegex(ValueError, "envelope"):
                    profile.verify({"operation": role, "schema": profile.INTERFACE_ENVELOPE})
                readiness = self.sample(role)["ready"]
                with self.assertRaisesRegex(ValueError, "native identity"):
                    profile.check_ready(readiness, role, profile.ceilings(role))

    def test_exposed_dispatch_is_finite(self):
        self.assertEqual(set(profile.OPERATIONS), {"controls", "dense", "evolution", "sparse", "heat",
                         "asymmetric", "spatial_controls", "plate_space_1", "plate_space_2", "plate_space_3",
                         "plate_time_1", "plate_time_2", "plate_time_3",
                         "interface_space_1", "interface_space_2", "interface_space_3",
                         "interface_time_1", "interface_time_2", "interface_time_3",
                         "interface_homogeneous", "interface_controls", "thermal_poisson", "statistics",
                         "nonsep_space_1", "nonsep_space_2", "nonsep_space_3",
                         "nonsep_time_1", "nonsep_time_2", "nonsep_time_3",
                         "copula_negative", "copula_independent", "copula_positive"})
        with self.assertRaisesRegex(ValueError, "UNSUPPORTED_PROFILE"):
            profile.run("/unused", "arbitrary")
