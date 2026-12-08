"""Independent counterexamples for the fixed Windows telemetry calibration."""
import ctypes as ct
import unittest

from asc import dev_windows_wfp as wfp
from asc.dev_windows_calibration_check import _provider


class NativeHeaderTests(unittest.TestCase):
    @unittest.skipUnless(ct.sizeof(ct.c_void_p) == 8, "the reviewed native ABI is x64")
    def test_header2_and_event2_x64_sdk_layout(self):
        # SDK fwpmtypes.h: header2 contains two 16-byte address unions and
        # a native-pointer-aligned FWP_BYTE_BLOB. EVENT2 has one pointer union.
        offsets = {"time": 0, "flags": 8, "version": 12, "protocol": 16, "local": 20,
                   "remote": 36, "local_port": 52, "remote_port": 54, "scope": 56,
                   "app": 64, "user_sid": 80, "family": 88, "package_sid": 96}
        self.assertEqual(ct.sizeof(wfp._Header), 104)
        self.assertEqual({key: getattr(wfp._Header, key).offset for key in offsets}, offsets)
        self.assertEqual((ct.sizeof(wfp._Event), wfp._Event.type.offset, wfp._Event.detail.offset),
                         (120, 104, 112))
        self.assertEqual((wfp._ClassifyDrop.filter.offset, wfp._ClassifyDrop.layer.offset,
                          wfp._ClassifyDrop.direction.offset, wfp._ClassifyDrop.loopback.offset), (0, 8, 24, 28))
        self.assertEqual((wfp._CapabilityDrop.filter.offset, wfp._CapabilityDrop.loopback.offset), (8, 16))
        self.assertEqual(wfp._REQUIRED_FLAGS, sum((1, 2, 4, 8, 16, 32, 256, 1024)))


class CalibrationProviderTests(unittest.TestCase):
    def test_matching_own_filter_needed_for_each_provider(self):
        for name in ("wfp", "security_5157"):
            good = {"status": "MATCHED", "native_error": None, "matched_filter_id": 403}
            if name == "wfp":
                good["event_type"] = "CLASSIFY_DROP"
            self.assertEqual(_provider(name, good, 403), "MATCHED")
            for updates in ({"matched_filter_id": 404}, {"matched_filter_id": float(403)},
                            {"matched_filter_id": True}, {"native_error": 5}, {"status": "NOT_OBSERVED"}):
                with self.subTest(name=name, updates=updates):
                    self.assertEqual(_provider(name, good | updates, 403), "INVALID")
            self.assertEqual(_provider(name, good | {"matched_filter_id": True}, True), "INVALID")
            missing = dict(good, status="NOT_OBSERVED", matched_filter_id=None)
            if name == "wfp":
                missing["event_type"] = None
                self.assertEqual(_provider(name, good | {"event_type": "CAPABILITY_DROP"}, 403), "INVALID")
            self.assertEqual(_provider(name, missing, 403), "NOT_OBSERVED")
            self.assertEqual(_provider(name, missing | {"status": "UNAVAILABLE", "native_error": 5}, 403),
                             "UNAVAILABLE")


def fixture():
    calibration = {"scope": "DISPOSABLE_WINDOWS_KNOWN_BLOCK", "status": "PASS", "code": None,
                   "cleanup_completed": True, "identity": {"program_sha256": "a"*64, "child_sha256": "b"*64,
                   "stage_manifest_sha256": "c"*64}, "phases": {},
                   "filter_control": {"status": "REMOVED", "session_closed": True, "cleanup_verified": True,
                                      "filters": {}}}
    for i, name in enumerate(("baseline", "blocked", "restored")):
        phase = {"pid": 8000+i, "is_appcontainer": False, "job_active_after": 0, "program_sha256": "a"*64, "exit_code": 0, "worker_reaped": True,
                 "start_utc_ns": 100+i*100, "end_utc_ns": 150+i*100,
                 "job_controls": {"assignment_verified": True, "kill_on_job_close": True,
                                  "active_process_limit": 1, "breakaway_allowed": False,
                                  "process_memory_limit_bytes": 134217728, "job_memory_limit_bytes": 134217728}}
        for j, proto in enumerate(("tcp", "udp")):
            filter_id = 150+j
            row = {"source_port": 41000+2*i+j, "dest_port": 42000+j, "observed": True,
                   "phase": "CONNECT" if j == 0 else "SEND", "outcome": "CONNECTED" if j == 0 else "SENT",
                   "winerror": None, "telemetry": None, "filter_id": None}
            if name == "blocked":
                row.update(observed=False, filter_id=filter_id, known_block_observed=True,
                           telemetry_verified=True, phase="WAIT" if j == 0 else "SEND",
                           outcome="WAIT_EXPIRED" if j == 0 else "SENT",
                           telemetry={"read_only": True,
                                      "wfp": {"status": "MATCHED", "event_type": "CLASSIFY_DROP",
                                              "matched_filter_id": filter_id, "native_error": None},
                                      "security_5157": {"status": "NOT_OBSERVED", "matched_filter_id": None,
                                                        "native_error": None}})
                calibration["filter_control"]["filters"][proto] = {
                    "filter_id": filter_id, "removal_verified": True, "readback_verified": True}
            phase[proto] = row
        calibration["phases"][name] = phase
    return calibration


class CalibrationAssessmentTests(unittest.TestCase):
    @staticmethod
    def worker():
        # The saved R24 sample has independent BFE and child receipts, with no
        # drop observed. Keeping it separate exercises cross-experiment contamination.
        import json
        from pathlib import Path
        record = Path(__file__).resolve().parents[1]/"evidence/construction_001/windows_loopback_flows.json"
        return json.loads(record.read_text(encoding="utf-8"))["report"]["receipt"]

    def assess(self, calibration, worker=None):
        from asc.dev_windows_calibration_check import assess_calibration
        return assess_calibration(calibration, self.worker() if worker is None else worker)

    def test_control_verified_but_separate_worker_timeouts_stay_open(self):
        assessment = self.assess(fixture())
        self.assertEqual((assessment["errors"], assessment["status"]), ([], "VERIFIED_CONTROL_TELEMETRY"))
        self.assertEqual(assessment["general_network_enforcement"], "HOLD")
        for flow in assessment["flows"].values():
            self.assertTrue(flow["known_block_verified"])
            self.assertTrue(flow["telemetry_verified"])
            self.assertEqual(flow["unforced_worker"], "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_native_access_denied_without_event_cannot_calibrate_a_provider(self):
        for native in (True, False):
            calibration = fixture()
            row = calibration["phases"]["blocked"]["udp"]
            row["telemetry"]["wfp"].update(status="NOT_OBSERVED", matched_filter_id=None, event_type=None)
            row.update(known_block_observed=native, telemetry_verified=False)
            if native:
                row.update(outcome="WINSOCK_ERROR", winerror=10013)
            calibration.update(status="HOLD", code="CALIBRATION_TELEMETRY_UNVERIFIED" if native else "KNOWN_BLOCK_UNVERIFIED")
            assessment = self.assess(calibration)
            self.assertEqual((assessment["errors"], assessment["status"]), ([], "HOLD"))
            self.assertTrue(assessment["flows"]["tcp"]["telemetry_verified"])
            flow = assessment["flows"]["udp"]
            self.assertIs(flow["known_block_verified"], native)
            self.assertFalse(flow["telemetry_verified"])
            self.assertEqual(flow["blocked_observation"], "WINSOCK_ACCESS_DENIED" if native else "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_provider_is_not_transferable_across_filter_ids_or_protocols(self):
        calibration = fixture()
        blocked = calibration["phases"]["blocked"]
        blocked["udp"]["telemetry"] = blocked["tcp"]["telemetry"]
        self.assertEqual(self.assess(calibration)["status"], "INVALID")
        calibration = fixture()
        calibration["phases"]["blocked"]["udp"]["outcome"] = "WAIT_EXPIRED"
        self.assertEqual(self.assess(calibration)["status"], "INVALID")

    def test_pid_reaping_identity_gates_and_filter_cleanup_required(self):
        for path, value in (
            (("filter_control","filters","udp","removal_verified"), False),
            (("filter_control","session_closed"), False), (("cleanup_completed",), False),
            (("phases","blocked","worker_reaped"), False), (("phases","blocked","pid"), True),
            (("phases","blocked","program_sha256"), "d"*64),
            (("phases","blocked","is_appcontainer"), 0),
            (("phases","blocked","job_active_after"), False),
            (("phases","restored","job_controls","assignment_verified"), 1),
            (("phases","blocked","start_utc_ns"), 99),
            (("phases","restored","udp","observed"), None),
            (("phases","baseline","tcp","outcome"), "WINSOCK_ERROR"),
            (("phases","blocked","udp","dest_port"), 42000),
            (("phases","blocked","udp","source_port"), None),
            (("phases","blocked","tcp","observed"), True),
        ):
            sample = fixture()
            obj = sample
            for part in path[:-1]:
                obj = obj[part]
            obj[path[-1]] = value
            with self.subTest(path=path):
                assessment = self.assess(sample)
                self.assertEqual(assessment["status"], "INVALID")
                self.assertTrue(assessment["errors"])
                self.assertFalse(any(v["telemetry_verified"] for v in assessment["flows"].values()))

    def test_delivery_requires_marker_as_well_as_source_match(self):
        from unittest.mock import Mock, patch
        from asc.dev_windows_block_control import _packet
        endpoint = Mock()
        with patch("asc.dev_windows_block_control.select.select", return_value=([endpoint], [], [])):
            for data, source, expected in ((b"ASC-UDP-F", ("127.0.0.1", 41001), True),
                                           (b"ASC-UDP-R", ("127.0.0.1", 41001), None),
                                           (b"ASC-UDP-F", ("127.0.0.1", 41002), None),
                                           (b"ASC-UDP-F", ("127.0.0.2", 41001), None)):
                endpoint.recvfrom.return_value = data, source
                self.assertIs(_packet(endpoint, False, b"F", 41001), expected)

    def test_security_provider_can_be_calibrated_independently_of_wfp(self):
        cal = fixture()
        row = cal["phases"]["blocked"]["tcp"]
        row["telemetry"]["wfp"].update(status="UNAVAILABLE", matched_filter_id=None, event_type=None, native_error=5)
        row["telemetry"]["security_5157"].update(status="MATCHED", matched_filter_id=row["filter_id"])
        a = self.assess(cal)
        self.assertEqual((a["status"], a["flows"]["tcp"]["providers"]),
                         ("VERIFIED_CONTROL_TELEMETRY", {"wfp":"UNAVAILABLE","security_5157":"MATCHED"}))

    def test_unforced_worker_requires_its_own_token_process_and_scoped_event(self):
        cal = fixture()
        worker = self.worker()
        obs = worker["observations"]
        obs["loopback_audit"] = {"status": "MATCHED", "event_id": 5157, "filter_origin": "AppContainer Loopback",
                                 "native_error": None, "policy_modified": False}
        worker["network"] = "IPV4_LOOPBACK_WFP_BLOCK_OBSERVED"
        self.assertEqual(self.assess(cal, worker)["flows"]["tcp"]["unforced_worker"],
                         "SECURITY_5157_APPCONTAINER_LOOPBACK_BLOCK")
        self.assertEqual(self.assess(cal, worker)["flows"]["udp"]["unforced_worker"], "HOLD_PENDING_EXPLICIT_DENIAL")
        obs["loopback_audit"]["filter_origin"] = "Different Filter"
        self.assertEqual(self.assess(cal, worker)["flows"]["tcp"]["unforced_worker"], "HOLD_PENDING_EXPLICIT_DENIAL")
        obs["child_controls"].update(tcp_phase="CONNECT", network_outcome="WINSOCK_ERROR", network_winerror=10013)
        self.assertEqual(self.assess(cal, worker)["flows"]["tcp"]["unforced_worker"], "WINSOCK_ACCESS_DENIED")
        obs["token_pid"] += 1
        self.assertEqual(self.assess(cal, worker)["flows"]["tcp"]["unforced_worker"], "UNVERIFIED_CONTROL")


class CaptureEvidenceTests(unittest.TestCase):
    def setUp(self):
        from asc.dev_windows_calibration_check import assess_capture
        self.assess = assess_capture
        self.row = {"requested": True, "scope": "SECOND_UNFORCED_ARITHMETIC_TRIAL", "acceptance_changed": False,
                    "sensor": {"status": "RESTORED", "code": None, "native_error": None, "original_mask": 8,
                               "requested_mask": 12, "active_mask": 12, "restored_mask": 8,
                               "collection_before": 1, "collection_after": 1, "write_attempted": True,
                               "change_applied": True, "cleanup_verified": True, "session_closed": True},
                    "flows": dict.fromkeys(("tcp","udp"), "HOLD_PENDING_EXPLICIT_DENIAL"),
                    "arithmetic_worker": CalibrationAssessmentTests.worker()}
        obs = self.row["arithmetic_worker"]["observations"]
        self.row["window_utc_ns"] = [obs["resume_utc_ns"] - 1, obs["reaped_utc_ns"] + 1]

    def test_restored_global_setting_cannot_confirm_either_worker_flow(self):
        observation = self.assess(self.row)
        self.assertEqual((observation["status"], observation["errors"]), ("RECORDED", []))
        self.assertEqual(observation["flows"], dict.fromkeys(("tcp","udp"), "HOLD_PENDING_EXPLICIT_DENIAL"))
        self.row["flows"]["tcp"] = "WFP_CAPABILITY_DROP"
        self.assertEqual(self.assess(self.row)["status"], "INVALID")

    def test_one_actual_worker_event_can_confirm_only_its_own_protocol(self):
        event = self.row["arithmetic_worker"]["observations"]["network_probe"]["udp_wfp"]
        event.update(status="MATCHED", event_type="CAPABILITY_DROP", package_sid_matched=True,
                     app_id_matched=True, flow_time_matched=True, loopback=True)
        self.row["flows"]["udp"] = "WFP_CAPABILITY_DROP"
        self.assertEqual(self.assess(self.row)["errors"], [])
        event["flow_time_matched"] = False
        self.assertEqual(self.assess(self.row)["status"], "INVALID")

    def test_all_saved_bits_survive_opt_in_and_reset(self):
        for field, value in (("original_mask", 4), ("requested_mask", 4), ("active_mask", 4),
                             ("restored_mask", 0), ("write_attempted", 1), ("change_applied", 1),
                             ("collection_before", True), ("collection_after", 0), ("session_closed", False),
                             ("status", "ACTIVE"), ("cleanup_verified", False), ("native_error", 5)):
            with self.subTest(field=field):
                forged = self.row | {"sensor": self.row["sensor"] | {field: value}}
                self.assertEqual(self.assess(forged)["status"], "INVALID")
        self.row["sensor"].update(original_mask=12, restored_mask=12, write_attempted=False, change_applied=False)
        self.assertEqual(self.assess(self.row)["errors"], [])

    def test_capture_selection_and_platform_gate_cannot_reuse_a_previous_process(self):
        for requested, sensor, status in ((False, None, "NOT_REQUESTED"),
                (True, {"status": "UNAVAILABLE", "code": "UNSUPPORTED_PLATFORM", "write_attempted": False}, "UNAVAILABLE")):
            row = self.row | {"requested": requested, "sensor": sensor, "arithmetic_worker": None, "window_utc_ns": None,
                              "flows": dict.fromkeys(("tcp","udp"), "NOT_RUN")}
            self.assertEqual(self.assess(row)["status"], status)
            self.assertEqual(self.assess(row | {"arithmetic_worker": self.row["arithmetic_worker"]})["status"], "INVALID")

    def test_old_worker_receipt_cannot_supply_an_opt_in_capture_event(self):
        window = self.row["window_utc_ns"]
        self.assertEqual(self.assess(self.row | {"window_utc_ns": [window[1], window[1] + 5_000_000]})["status"],
                         "INVALID")


class FailureAuditEvidenceTests(unittest.TestCase):
    def setUp(self):
        from asc.dev_windows_audit_check import assess_audit_capture
        from asc.dev_windows_calibration_check import assess_calibration
        self.assess = assess_audit_capture
        sensor = {"status": "RESTORED", "code": None, "native_error": None, "cleanup_verified": True,
                  "subcategory": "0cce9226-69ae-11d9-bed3-505054503030", "baseline_flags": 0,
                  "requested_flags": 2, "active_flags": 2, "rollback_flags": 4, "pre_rollback_flags": 2, "restored_flags": 0,
                  "baseline_effective_flags": 0, "active_effective_flags": 2, "restored_effective_flags": 0,
                  "raw_restored": True, "effective_restored": True, "write_attempted": True, "change_applied": True}
        sensor["privilege_windows"] = self.privilege_windows([2, 4])
        cal, worker = fixture(), CalibrationAssessmentTests.worker()
        obs = worker["observations"]
        start, end = obs["resume_utc_ns"], obs["reaped_utc_ns"]
        obs["network_probe"].update(tcp_destination_port=49010, udp_destination_port=49011)
        obs["audit_flows"] = {}
        for name, protocol, source, target in (
                ("tcp", 6, obs["child_controls"]["tcp_source_port"], 49010),
                ("udp", 17, obs["child_controls"]["udp_probe"]["source_port"], 49011)):
            obs["audit_flows"][name] = {
                "query": {"pid": worker["usage"]["worker_pid"], "protocol": protocol, "source_port": source,
                          "dest_port": target, "start_utc_ns": start, "end_utc_ns": end},
                "event": {"status": "NOT_OBSERVED", "event_id": 5157, "origin_class": None,
                          "native_error": None, "policy_modified": False},
            }
        for i, phase in enumerate(("baseline", "blocked", "restored")):
            cal["phases"][phase].update(start_utc_ns=start-1000+i*100, end_utc_ns=start-950+i*100)
        self.row = {"scope": "HOSTED_FILTERING_FAILURE_AUDIT", "requested": True, "acceptance_changed": False,
                    "sensor": sensor, "calibration": cal, "calibration_assessment": assess_calibration(cal, worker),
                    "arithmetic_worker": worker, "worker_errors": [], "window_utc_ns": [start-1100, end+100],
                    "manager_error": None}

    @staticmethod
    def privilege_windows(flags):
        return [{"requested_flags": value, "original_thread_token_absent": True, "enabled_verified": True,
                 "setter_called": True, "thread_token_restored": True, "thread_finished": True} for value in flags]

    def test_positive_control_and_enabled_audit_cannot_identify_missing_flow_events(self):
        a = self.assess(self.row)
        self.assertEqual((a["status"], a["errors"]), ("RECORDED", []))
        self.assertEqual(a["general_network_enforcement"], "HOLD")
        for flow in a["flows"].values():
            self.assertEqual(flow["audit_event"], "NOT_OBSERVED")
            self.assertTrue(flow["control_known_block_verified"])
            self.assertEqual(flow["verdict"], "HOLD_PENDING_EXPLICIT_DENIAL")

    def test_a_flow_event_and_a_reason_for_denial_are_separate_facts(self):
        events = self.row["arithmetic_worker"]["observations"]["audit_flows"]
        for origin, verdict in (("APPCONTAINER_LOOPBACK", "SECURITY_5157_APPCONTAINER_LOOPBACK_BLOCK"),
                                ("OTHER_DOCUMENTED_BLOCK", "SECURITY_5157_FLOW_BLOCK"),
                                ("UNATTRIBUTED", "SECURITY_5157_FLOW_BLOCK")):
            events["udp"]["event"].update(status="MATCHED", origin_class=origin)
            a = self.assess(self.row)
            self.assertEqual(a["errors"], [])
            self.assertEqual((a["flows"]["udp"]["verdict"], a["flows"]["udp"]["filter_origin"]), (verdict, origin))
            self.assertEqual(a["flows"]["tcp"]["verdict"], "HOLD_PENDING_EXPLICIT_DENIAL")
        events["udp"]["event"]["origin_class"] = "Unknown privileged rule"
        self.assertEqual(self.assess(self.row)["status"], "INVALID")

    def test_same_source_port_or_sid_cannot_replace_the_actual_pid_destination_or_time(self):
        audit = self.row["arithmetic_worker"]["observations"]["audit_flows"]
        tcp, udp = audit["tcp"], audit["udp"]
        tcp["event"].update(status="MATCHED", origin_class="APPCONTAINER_LOOPBACK")
        query = tcp["query"]
        for key, wrong in (("pid", self.row["calibration"]["phases"]["blocked"]["pid"]),
                           ("protocol", udp["query"]["protocol"]), ("source_port", query["source_port"] + 1),
                           ("dest_port", udp["query"]["dest_port"]), ("start_utc_ns", query["start_utc_ns"] - 1),
                           ("end_utc_ns", query["end_utc_ns"] + 1), ("pid", float(query["pid"]))):
            with self.subTest(key=key, wrong=wrong):
                tcp["query"] = query | {key: wrong}
                a = self.assess(self.row)
                self.assertEqual(a["status"], "INVALID")
                self.assertNotIn("5157", a["flows"]["tcp"]["verdict"])
        tcp["query"] = query

    def test_zero_system_flags_require_explicit_none_rollback_and_honest_equivalence(self):
        sensor = self.row["sensor"]
        sensor.update(restored_flags=4, restored_effective_flags=4, raw_restored=False)
        a = self.assess(self.row)
        self.assertEqual((a["errors"], a["status"]), ([], "RECORDED"))
        self.assertEqual(a["restoration"], {"raw_system_flags_equal": False, "system_audit_bits_restored": True,
                                           "broker_effective_audit_bits_restored": True})
        for changes in ({"raw_restored": True}, {"rollback_flags": 0}, {"rollback_flags": None}, {"pre_rollback_flags": 0},
                        {"restored_flags": 1}, {"restored_effective_flags": 1}, {"effective_restored": False},
                        {"active_effective_flags": 0}, {"active_flags": 0}, {"subcategory": "a different UUID"},
                        {"cleanup_verified": 1}, {"write_attempted": False}):
            with self.subTest(changes=changes):
                self.assertEqual(self.assess(self.row | {"sensor": sensor | changes})["status"], "INVALID")

    def test_existing_success_or_failure_bits_are_preserved(self):
        for raw in (1, 2, 3, 4):
            effective = raw & 3
            required = effective | 2
            changed = required != raw
            sensor = self.row["sensor"] | {
                "baseline_flags": raw, "requested_flags": required, "active_flags": required, "restored_flags": raw,
                "baseline_effective_flags": effective, "active_effective_flags": required, "restored_effective_flags": effective,
                "rollback_flags": raw if changed else None, "write_attempted": changed, "change_applied": changed,
                "pre_rollback_flags": required if changed else None,
                "privilege_windows": self.privilege_windows([required, raw] if changed else []),
            }
            with self.subTest(raw=raw):
                self.assertEqual(self.assess(self.row | {"sensor": sensor})["errors"], [])
                self.assertEqual(self.assess(self.row | {"sensor": sensor | {"active_flags": 0}})["status"], "INVALID")
                if not changed:
                    self.assertEqual(self.assess(self.row | {"sensor": sensor | {"rollback_flags": 4}})["status"], "INVALID")

    def test_restoration_failure_and_out_of_window_reuse_never_verify_the_run(self):
        cal = self.row["calibration"]
        for changes in ({"window_utc_ns": self.row["window_utc_ns"][::-1]},
                        {"window_utc_ns": [cal["phases"]["restored"]["end_utc_ns"], self.row["window_utc_ns"][1]]},
                        {"manager_error": {"operation": "AUDIT_RESTORE_FAILED", "native_error": 5}},
                        {"calibration_assessment": {}}, {"arithmetic_worker": None}, {"calibration": None}):
            with self.subTest(keys=list(changes)):
                self.assertEqual(self.assess(self.row | changes)["status"], "INVALID")

    def test_failed_acquisition_preserves_actual_rollback_readback_without_worker_claims(self):
        sensor = self.row["sensor"] | {"status": "UNAVAILABLE", "code": "AUDIT_SET", "native_error": 1314,
                                      "active_flags": None, "active_effective_flags": None, "change_applied": False}
        row = self.row | {"sensor": sensor, "calibration": None, "calibration_assessment": None,
                          "arithmetic_worker": None, "window_utc_ns": None}
        a = self.assess(row)
        self.assertEqual(a["status"], "INVALID")
        self.assertTrue(a["restoration"]["raw_system_flags_equal"])
        self.assertTrue(a["restoration"]["broker_effective_audit_bits_restored"])
        self.assertFalse(a["flows"])

    def test_each_privileged_setter_finishes_with_its_thread_token_restored(self):
        sensor = self.row["sensor"]
        for field in ("original_thread_token_absent", "enabled_verified", "setter_called", "thread_token_restored", "thread_finished"):
            windows = self.privilege_windows([2, 4])
            windows[1][field] = 1
            with self.subTest(field=field):
                self.assertEqual(self.assess(self.row | {"sensor": sensor | {"privilege_windows": windows}})["status"], "INVALID")
        for flags in ([], [2], [2, 0], [2, 4, 2]):
            with self.subTest(flags=flags):
                self.assertEqual(self.assess(self.row | {"sensor": sensor | {"privilege_windows": self.privilege_windows(flags)}})["status"], "INVALID")
