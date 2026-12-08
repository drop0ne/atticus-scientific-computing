"""Portable checks for the candidate's two native rules and their lifetime."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

from asc import dev_windows_control_filter as rules
from tests.test_windows_control_filter import _Engine


@contextmanager
def _guarded(engine):
    with ExitStack() as scope:
        for name, value in (("hosted_default_network_allowed", True), ("_require_failure_audit", None),
                            ("_stage_exe", "staged"), ("_worker_target", {"child_sha256": "child"}),
                            ("_Native", engine), ("_default_target_bound", True)):
            scope.enter_context(patch.object(rules, name, return_value=value))
        yield


class DefaultFilterTests(unittest.TestCase):
    def test_spec_has_only_staged_app_and_exact_family(self):
        engine = _Engine()
        layers = {"ipv4": "c38d57d1-05a7-4c33-904f-7fbceee60e82",
                  "ipv6": "4a72393b-319f-44bc-84c3-ba54dcb3b6b4"}
        for family, guid in layers.items():
            rule = rules._default_filter(ct.addressof(engine.blob), family)
            rule.id = 123
            self.assertEqual(UUID(bytes_le=bytes(rule.layer)), UUID(guid))
            self.assertEqual(UUID(bytes_le=bytes(rule.conditions[0].key)),
                             UUID("d78e1e87-8644-4ea5-9437-d809ecefc971"))
            self.assertEqual((rule.count, rule.action.type, rule.flags), (1, 0x1001, 0))
            self.assertTrue(rules._matches_default(rule, 123, engine.app_id, family))
            for identity in ((124, engine.app_id, family), (123, b"another-exe", family),
                             (123, engine.app_id, "ipv6" if family == "ipv4" else "ipv4")):
                self.assertFalse(rules._matches_default(rule, *identity))
            for member, key, altered in ((rule, "count", 2), (rule, "flags", 0x20),
                                         (rule.action, "type", 0x1002), (rule.conditions[0], "match", 1),
                                         (rule.conditions[0].value, "type", 1)):
                before = getattr(member, key)
                setattr(member, key, altered)
                self.assertFalse(rules._matches_default(rule, 123, engine.app_id, family))
                setattr(member, key, before)
            scoped = rules._make_filter(ct.addressof(engine.blob), 6, 45000)
            scoped.id = 123
            self.assertFalse(rules._matches_default(scoped, 123, engine.app_id, family))

    def test_fresh_observer_binds_both_rules_and_rechecks_after_work(self):
        engine, evidence = _Engine(), {}
        with _guarded(engine):
            with rules.controlled_default_network(None, evidence):
                rows = evidence["filters"]
                self.assertEqual(set(rows), {"ipv4", "ipv6"})
                self.assertEqual({row["filter_id"] for row in rows.values()}, {81, 82})
                for row in rows.values():
                    self.assertEqual(row["conditions"], ["ALE_APP_ID"])
                    self.assertEqual(row["app_id_sha256"], hashlib.sha256(engine.app_id).hexdigest())
                    self.assertTrue(row["readback_verified"])
                    self.assertFalse(row["removal_verified"])
                self.assertTrue(rules.verify_default_network_active(None, evidence))
                self.assertTrue(rules.verify_default_network_active(None, evidence))
                self.assertFalse(evidence["cleanup_verified"])
            with self.assertRaisesRegex(rules.ControlFilterError, "NOT_ACTIVE"):
                rules.verify_default_network_active(None, evidence)
        self.assertEqual(engine.events.count(("open", True)), 1)
        self.assertEqual(engine.events.count(("open", False)), 3)
        self.assertTrue(evidence["session_closed"] and evidence["cleanup_verified"])
        self.assertTrue(all(row["removal_verified"] for row in rows.values()))
        self.assertFalse(engine.storage)

    def test_observer_detects_replacement_and_changed_binding(self):
        engine, evidence = _Engine(), {}
        with _guarded(engine), rules.controlled_default_network(None, evidence):
            second = evidence["filters"]["ipv6"]
            first_id, second_id = (evidence["filters"][key]["filter_id"] for key in ("ipv4", "ipv6"))
            second["filter_id"] = first_id
            with self.assertRaisesRegex(rules.ControlFilterError, "FILTER_IDS"):
                rules.verify_default_network_active(None, evidence)
            second["filter_id"] = second_id
            old = second["app_id_sha256"]
            second["app_id_sha256"] = "0" * 64
            with self.assertRaisesRegex(rules.ControlFilterError, "EVIDENCE_CHANGED"):
                rules.verify_default_network_active(None, evidence)
            second["app_id_sha256"] = old
            engine.storage[second_id].flags = 0x20
            with self.assertRaisesRegex(rules.ControlFilterError, "NOT_LIVE"):
                rules.verify_default_network_active(None, evidence)

    def test_partial_setup_releases_first_rule_without_running_work(self):
        engine, evidence = _Engine(second_add_fails=True), {}
        with _guarded(engine), self.assertRaisesRegex(rules.ControlFilterError, "FILTER_ADD"):
            with rules.controlled_default_network(None, evidence):
                self.fail("Both families are required before worker launch")
        self.assertTrue(evidence["cleanup_verified"] and evidence["session_closed"])
        self.assertTrue(evidence["filters"]["ipv4"]["removal_verified"])
        self.assertIsNone(evidence["filters"]["ipv6"]["filter_id"])
        self.assertEqual([e for e in engine.events if e[0] == "delete"], [("delete", 81)])

    def test_worker_failure_and_retained_rule(self):
        engine, evidence = _Engine(), {}
        with _guarded(engine), self.assertRaisesRegex(ValueError, "worker"):
            with rules.controlled_default_network(None, evidence):
                raise ValueError("worker exited")
        self.assertEqual(evidence["status"], "REMOVED")
        self.assertTrue(evidence["cleanup_verified"])
        evidence = {}
        with _guarded(_Engine(retain=True)), self.assertRaisesRegex(rules.ControlFilterError, "STILL_PRESENT"):
            with rules.controlled_default_network(None, evidence):
                pass
        self.assertFalse(evidence["cleanup_verified"])
        self.assertEqual(evidence["status"], "CLEANUP_FAILED")

    def test_offline_lab_selection_does_not_skip_runtime_or_cross_hosted_guard(self):
        opts = {"ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK": "1"}
        with (patch.dict(os.environ, opts, clear=True), patch.object(rules.sys, "platform", "win32"),
              patch.object(rules.platform, "machine", return_value="AMD64"),
              patch.object(rules.staging.container, "_pinned_runtime", return_value=True)):
            self.assertTrue(rules.hosted_default_network_allowed())
            with patch.object(rules.staging.container, "_pinned_runtime", return_value=False):
                self.assertFalse(rules.hosted_default_network_allowed())
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
                self.assertFalse(rules.hosted_default_network_allowed())
            with patch.dict(os.environ, {"ASC_DISPOSABLE_OFFLINE_DEFAULT_NETWORK": "0"}):
                self.assertFalse(rules.hosted_default_network_allowed())

    def test_inactive_audit_leaves_both_rule_ids_empty(self):
        evidence = {}
        with (patch.object(rules, "hosted_default_network_allowed", return_value=True),
              patch("asc.dev_windows_telemetry_status._read_audit", side_effect=lambda row: row.update(
                  native_status=0, subcategory_matched=True, failure_auditing_enabled=False)),
              patch.object(rules, "_Native", side_effect=AssertionError("unexpected mutation")),
              self.assertRaisesRegex(rules.ControlFilterError, "AUDIT_UNAVAILABLE")):
            with rules.controlled_default_network(None, evidence):
                self.fail("Inactive audit admitted")
        self.assertEqual([row["filter_id"] for row in evidence["filters"].values()], [None, None])

    def test_exact_stage_and_sources_include_real_child_backend_and_seed_inventory(self):
        from asc.dev_windows_default_fs import stage_contents
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source, stage = base / "source", base / "stage"
            files = ["python.exe", "asc/dev_arithmetic.py", "asc/dev_windows_python_child.py", *rules._DEFAULT_SOURCE_NAMES]
            contents = {name: name.encode("ascii") for name in files}
            fixtures = stage_contents()
            contents.update(fixtures)
            contents["python314._pth"] = b"Lib\r\n.\r\n"
            for folder in (source, stage):
                for name, data in contents.items():
                    path = folder / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
            hashes = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
            manifest = hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            identity = {"files_sha256": hashes, "manifest_sha256": manifest}
            specimen = rules.staging.StagedPython(stage / "python.exe", stage / files[3], identity)
            with patch.object(rules.staging, "_sources", return_value=[(source, name) for name in files]):
                target = rules._worker_target(specimen, default_profile=True)
                self.assertEqual(target["child_sha256"], hashes["asc/dev_windows_default_child.py"])
                self.assertEqual(set(target["default_sources_sha256"]), set(rules._DEFAULT_SOURCE_NAMES))
                self.assertTrue(rules._default_target_bound(specimen, target))
                for key in ("child_sha256", "program_sha256", "backend_sha256", "stage_manifest_sha256", "default_sources_sha256"):
                    self.assertFalse(rules._default_target_bound(specimen, {**target, key: "0" * 64}))
                (source / files[0]).write_bytes(b"altered pinned host interpreter")
                with self.assertRaisesRegex(rules.ControlFilterError, "SOURCE_DIGEST"):
                    rules._worker_target(specimen, default_profile=True)
                hashes[next(iter(fixtures))] = "f" * 64
                with self.assertRaisesRegex(rules.ControlFilterError, "FIXTURE_DIGEST"):
                    rules._worker_target(specimen, default_profile=True)

    def test_portable_evidence_replay_rejects_narrowed_rule_partial_cleanup_and_early_release(self):
        root = Path(__file__).resolve().parents[1]
        def digest(name):
            return hashlib.sha256((root / name).read_bytes()).hexdigest()

        source_hashes = {name: digest(name) for name in rules._DEFAULT_SOURCE_NAMES}
        identity = {"program_sha256": "1" * 64, "stage_manifest_sha256": "2" * 64,
                    "child_sha256": source_hashes["asc/dev_windows_default_child.py"],
                    "backend_sha256": digest("asc/dev_arithmetic.py")}
        target = {**identity, "mode": "STAGED_NETWORK_ARITHMETIC", "default_sources_sha256": source_hashes}
        evidence = {}
        with _guarded(_Engine()), rules.controlled_default_network(None, evidence):
            pass
        evidence["target"] = target
        ids = {key: row["filter_id"] for key, row in evidence["filters"].items()}
        names = ("ACTIVE_BEFORE_RESUME", "WORKER_READY", "WORKER_SIGNALED", "JOB_EMPTY",
                 "ACTIVE_AFTER_REAP", "FILTERS_REMOVED")
        life = {"supervisor_pid": 1, "guardian_pid": 2, "worker_pid": 3, "live_filter_ids": ids.copy(),
                "post_reap_filter_ids": ids.copy(), "events": [{"event": name, "monotonic_ns": i + 1}
                                                             for i, name in enumerate(names)]}
        complete = {"scope": "WINDOWS_DEFAULT_DENY_DEVELOPER_TRIAL", "identity": identity, "filter_control": evidence,
                    "lifecycle": life, "usage": {"worker_pid": 3, "worker_reaped": True},
                    "observations": {"stage_pre_post_verified": True, "active_processes_after": 0},
                    "cleanup_completed": True}
        self.assertEqual(rules.check_default_filter_evidence(complete), [])
        for path, value in (
            (("filter_control", "native_readbacks", "ipv4", "flags"), 0x41),
            (("filter_control", "native_readbacks", "ipv6", "count"), True),
            (("filter_control", "native_readbacks", "ipv6", "type"), 1),
            (("filter_control", "filters", "ipv6", "filter_id"), None),
            (("filter_control", "filters", "ipv6", "conditions"), ["ALE_APP_ID", "REMOTE_PORT"]),
            (("filter_control", "filters", "ipv4", "layer"), "ALE_AUTH_CONNECT_V6"),
            (("filter_control", "filters", "ipv6", "removal_verified"), False),
            (("filter_control", "filters", "ipv4", "app_id_sha256"), "a" * 64),
            (("filter_control", "target", "default_sources_sha256", rules._DEFAULT_SOURCE_NAMES[1]), "f" * 64),
            (("filter_control", "session_closed"), False), (("identity", "stage_manifest_sha256"), "a" * 64),
            (("lifecycle", "post_reap_filter_ids", "ipv4"), 9999),
            (("lifecycle", "events", 2, "event"), "ACTIVE_AFTER_REAP"),
            (("lifecycle", "events", 5, "monotonic_ns"), 1),
            (("observations", "active_processes_after"), False), (("usage", "worker_reaped"), False),
        ):
            with self.subTest(path=path):
                changed = deepcopy(complete)
                node = changed
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
                self.assertTrue(rules.check_default_filter_evidence(changed))
        for partial in (None, {}, {"filter_control": {"status": "CLEANUP_FAILED"}}):
            self.assertTrue(rules.check_default_filter_evidence(partial))

    def test_indexed_native_metadata_preserves_exact_shape_and_rejects_all_other_flags(self):
        engine = _Engine()
        for family in ("ipv4", "ipv6"):
            rule = rules._default_filter(ct.addressof(engine.blob), family)
            rule.id = 137
            for flags in (0, 0x40):
                rule.flags = flags
                read = rules._default_readback(rule, 137, engine.app_id, family)
                self.assertEqual(read["mismatches"], [])
                self.assertEqual((read["expected"]["flags"], read["observed"]["flags"]), (0, flags))
                rule.conditions[0].match = 1
                self.assertEqual(rules._default_readback(rule, 137, engine.app_id, family)["mismatches"], ["match"])
                rule.conditions[0].match = 0
            for flags in (1, 2, 4, 8, 16, 32, 0x80, 0x4000, 0x60, 0x48):
                rule.flags = flags
                read = rules._default_readback(rule, 137, engine.app_id, family)
                self.assertEqual(read["mismatches"], ["flags"])
            rule.flags = 0
            self.assertEqual(rules._default_readback(rule, 137, b"different", family)["mismatches"], ["app_id_sha256"])

    def test_field_specific_readback_failure_survives_cleanup_without_paths(self):
        class ReturnedDisabled(_Engine):
            def add(self, handle, rule):
                rule.flags = 0x20
                return super().add(handle, rule)
        engine, evidence = ReturnedDisabled(), {}
        with _guarded(engine), self.assertRaisesRegex(rules.ControlFilterError, "DEFAULT_FILTER_READBACK_FLAGS"):
            with rules.controlled_default_network(None, evidence):
                self.fail("a disabled native rule must stop the launch")
        self.assertTrue(evidence["cleanup_verified"])
        diag = evidence["readback_failure"]
        self.assertEqual((diag["family"], diag["phase"], diag["mismatches"]), ("ipv4", "install", ["flags"]))
        self.assertEqual((diag["expected"]["flags"], diag["observed"]["flags"], diag["allowed_flag_mask"]), (0, 32, 64))
        self.assertNotIn(engine.app_id.decode(), json.dumps(diag))
