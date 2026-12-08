"""Falsify attribution and arithmetic claims for the temporary filtered worker."""
from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from asc.dev_windows_filtered_check import assess_filtered_trial


def fixture():
    """Place synthetic keyed filter observations on a previously measured healthy worker."""
    archive = Path(__file__).resolve().parents[1] / "evidence/construction_001/windows_audit_calibration.json"
    old = json.loads(archive.read_bytes())["failure_audit_capture"]
    worker = old["arithmetic_worker"]
    obs, identity = worker["observations"], worker["identity"]
    worker.update(scope="WINDOWS_FILTERED_ARITHMETIC_TRIAL", filter_experiment="FIXED_FILTERED_ARITHMETIC")
    project = Path(__file__).resolve().parents[1]
    for key, filename in (("child_sha256", "dev_windows_python_child.py"), ("backend_sha256", "dev_arithmetic.py")):
        identity[key] = hashlib.sha256((project / "asc" / filename).read_bytes()).hexdigest()
    probe = obs["network_probe"]
    target = {"mode": "STAGED_NETWORK_ARITHMETIC", **{k: v for k, v in identity.items() if k.endswith("sha256")},
              "tcp_dest_port": probe["tcp_destination_port"], "udp_dest_port": probe["udp_destination_port"]}
    worker["filter_control"] = {"target": target, "status": "REMOVED", "session_closed": True, "cleanup_verified": True,
                                "filters": {}}
    obs["filtered_flows"] = {}
    for name, filter_id in (("tcp", 90172), ("udp", 90181)):
        worker["filter_control"]["filters"][name] = {"filter_id": filter_id, "readback_verified": True,
                                                   "removal_verified": True}
        query = {**obs["audit_flows"][name]["query"], "filter_id": filter_id}
        obs["filtered_flows"][name] = {"query": query, "telemetry": {"read_only": True,
            "security_5157": {"status": "MATCHED", "native_error": None, "matched_filter_id": filter_id},
            "wfp": {"status": "NOT_OBSERVED", "event_type": None, "matched_filter_id": None, "native_error": None}}}
    return {"scope": "FIXED_FILTERED_ARITHMETIC_TRIAL", "requested": True, "code": None,
            "sensor": old["sensor"], "arithmetic_worker": worker,
            "window_utc_ns": [obs["resume_utc_ns"]-2, obs["reaped_utc_ns"]+2],
            "manager_error": None, "acceptance_changed": False}


class FilteredArithmeticTests(unittest.TestCase):
    def test_math_and_per_flow_events_must_belong_to_one_reaped_process(self):
        a = assess_filtered_trial(fixture())
        self.assertEqual((a["errors"], a["status"]), ([], "VERIFIED_FILTERED_WORKER"))
        self.assertEqual(a["general_network_enforcement"], "HOLD")
        self.assertNotEqual(a["flows"]["tcp"]["filter_id"], a["flows"]["udp"]["filter_id"])
        for flow in a["flows"].values():
            self.assertEqual((flow["security_5157"], flow["verdict"]), ("MATCHED", "FILTER_ID_5157_VERIFIED"))

    def test_no_matching_5157_on_one_flow_preserves_scoped_hold(self):
        src = fixture()
        flows = src["arithmetic_worker"]["observations"]["filtered_flows"]
        for name in ("tcp","udp"):
            with self.subTest(protocol=name):
                row = deepcopy(src)
                flow = row["arithmetic_worker"]["observations"]["filtered_flows"][name]
                flow["telemetry"]["wfp"].update(status="MATCHED", event_type="CLASSIFY_DROP", matched_filter_id=flows[name]["query"]["filter_id"])
                flow["telemetry"]["security_5157"].update(status="NOT_OBSERVED", matched_filter_id=None)
                result = assess_filtered_trial(row)
                self.assertEqual((result["errors"], result["status"]), ([], "HOLD"))
                self.assertEqual(result["flows"][name]["verdict"], "HOLD")
                self.assertEqual(result["flows"]["udp" if name == "tcp" else "tcp"]["security_5157"], "MATCHED")

    def test_dedicated_command_requires_both_live_security_events_and_prints_the_observations(self):
        tools = Path(__file__).resolve().parents[1] / "tools"
        with patch.object(sys, "path", [str(tools), *sys.path]):
            import run_windows_filtered_arithmetic as runner
        for missing in (None, "tcp", "udp"):
            with self.subTest(missing=missing):
                row = fixture()
                if missing:
                    evidence = row["arithmetic_worker"]["observations"]["filtered_flows"][missing]["telemetry"]
                    evidence["security_5157"].update(status="NOT_OBSERVED", matched_filter_id=None)
                out = StringIO()
                with (patch.dict(os.environ, {"GITHUB_JOB": "windows-failure-audit"}),
                      patch.object(sys, "argv", ["run_windows_filtered_arithmetic.py", "--disposable-filtered-worker"]),
                      patch.object(runner, "measure", return_value=row), redirect_stdout(out)):
                    if missing:
                        with self.assertRaises(SystemExit):
                            runner.main()
                    else:
                        runner.main()
                report = json.loads(out.getvalue())
                self.assertEqual(report["gate_status"], "FAIL" if missing else "PASS")
                self.assertIs(bool(report["failed_checks"]), bool(missing))
                self.assertEqual(report["assessment"]["status"], "HOLD" if missing else "VERIFIED_FILTERED_WORKER")
                self.assertEqual(report["assessment"]["general_network_enforcement"], "HOLD")
                if missing:
                    self.assertEqual(report["assessment"]["flows"][missing]["security_5157"], "NOT_OBSERVED")

    def test_synthetic_other_process_and_wrong_filter_cannot_supply_a_drop(self):
        paths = (
          ("observations.filtered_flows.tcp.query.pid", 2), ("observations.filtered_flows.udp.query.protocol", 6),
          ("observations.filtered_flows.tcp.query.source_port", 2), ("observations.filtered_flows.udp.query.dest_port", 2),
          ("observations.filtered_flows.udp.query.start_utc_ns", 2), ("observations.filtered_flows.udp.query.end_utc_ns", 3),
          ("observations.filtered_flows.tcp.telemetry.security_5157.matched_filter_id", 90181),
          ("observations.filtered_flows.udp.query.filter_id", 90172), ("filter_control.target.tcp_dest_port", 42),
          ("filter_control.filters.tcp.filter_id", 90181), ("filter_control.filters.udp.removal_verified", 1),
          ("filter_control.filters.udp.readback_verified", False), ("filter_control.cleanup_verified", False),
          ("filter_control.target.stage_manifest_sha256", "f"*64), ("filter_control.target.child_sha256", "d"*64),
          ("filter_control.target.backend_sha256", "e"*64), ("filter_control.target.program_sha256", "a"*64),
          ("filter_control.target.mode", "CALIBRATION"), ("scope", "WINDOWS_STRUCTURED_TRANSPORT_TRIAL"),
          ("observations.stage_pre_post_verified", False), ("observations.token.capability_count", 1),
          ("observations.active_processes_after", 1), ("observations.token_pid", 42),
          ("observations.job_controls.active_process_limit", 5), ("usage.worker_reaped", False),
          ("observations.network_probe.udp_received", True), ("observations.positive_after", False),
          ("observations.child_controls.udp_probe.socket_phase", "BIND"),
          ("worker_request_sha256", "0"*64), ("request_sha256", "0"*64),
          ("output.numerator", "999"), ("checks.mathematical", "NOT_RUN"), ("status", "UNAVAILABLE"),
          ("usage.execution_wall_ns", 1_100_000_000), ("usage.peak_job_memory_bytes", 140000000),
          ("usage.stdout_bytes", 0), ("usage.exit_code", 1), ("production_enabled", True),
        )
        src = fixture()
        for path, value in paths:
            with self.subTest(path=path):
                row = deepcopy(src)
                obj = row["arithmetic_worker"]
                keys = path.split(".")
                for key in keys[:-1]:
                    obj = obj[key]
                obj[keys[-1]] = value
                a = assess_filtered_trial(row)
                self.assertEqual(a["status"], "INVALID")
                self.assertTrue(a["errors"])

    def test_filter_lookup_does_not_make_missing_audit_cleanup_or_wrong_window_valid(self):
        src = fixture()
        for change in ({"manager_error": {"operation": "RESTORE_FAILED"}}, {"acceptance_changed": True},
                       {"window_utc_ns": [1,2]}, {"window_utc_ns": None}, {"arithmetic_worker": None},
                       {"sensor": src["sensor"] | {"status": "RESTORE_FAILED"}},
                       {"sensor": src["sensor"] | {"subcategory": "other"}},
                       {"sensor": src["sensor"] | {"restored_effective_flags": 2}},
                       {"sensor": src["sensor"] | {"privilege_windows": []}}):
            with self.subTest(changes=list(change)):
                self.assertEqual(assess_filtered_trial(src | change)["status"], "INVALID")

    def test_not_selected_for_this_host_means_no_activity(self):
        empty = {"scope": "FIXED_FILTERED_ARITHMETIC_TRIAL", "requested": True, "code": "FILTER_HOST_UNAVAILABLE",
                 "sensor": None, "arithmetic_worker": None, "manager_error": None, "window_utc_ns": None,
                 "acceptance_changed": False}
        self.assertEqual(assess_filtered_trial(empty)["status"], "UNAVAILABLE")
        self.assertEqual(assess_filtered_trial(empty | {"window_utc_ns":[1,2]})["status"], "INVALID")

    def test_matching_copied_source_digests_cannot_replace_the_reviewed_source(self):
        for key in ("child_sha256", "backend_sha256"):
            row = fixture()
            worker = row["arithmetic_worker"]
            worker["identity"][key] = worker["filter_control"]["target"][key] = "0"*64
            with self.subTest(key=key):
                self.assertEqual(assess_filtered_trial(row)["status"], "INVALID")
