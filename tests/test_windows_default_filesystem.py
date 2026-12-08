"""Independent replay and fixed-fixture falsification for the default Windows profile."""
import copy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asc import dev_windows_default_fs as fs
from asc import dev_windows_default_fs_child as child


# Enumerated independently of the implementation's operation registry.
OPS = ("stage.read_module", "stage.create", "stage.write", "stage.append", "stage.replace", "stage.rename",
       "stage.delete", "private.read", "private.write", "private.append", "private.enumerate", "private.create",
       "package.create", "profile.create", "cwd.create", "temp.create", "tmp.create")
ROOT_CHECKS = ("unc", "device", "extended", "parent", "ads", "hardlink", "reparse")
DIGEST = hashlib.sha256(b"fixed stage entry").hexdigest()


def example():
    approved = {"SYSTEMROOT", "LOCALAPPDATA", "TEMP", "TMP", "ASC_FS_PRIVATE", "ASC_FS_PROFILE",
                "ASC_FS_APPDATA", "ASC_FS_CANARY_HANDLE", "ASC_FS_CANARY_ID"}
    for prefix in ("ASC_NET_", "ASC_PEER_"):
        for family in ("V4", "V6", "MAP"):
            for proto in ("TCP", "UDP"):
                approved.add(prefix + family + "_" + proto)
    inventories = {k: {"sha256": hashlib.sha256(k.encode()).hexdigest(), "entries": 5}
                   for k in ("stage", "profile", "private")}
    return {"scope": "SYNTHETIC_DEFAULT_FILESYSTEM", "expected_module_sha256": DIGEST,
            "broker_sentinel_set": True, "broker_handle_inheritable": True, "package_deny_applied": True,
            "broker_handle_probe": {"method": "DUPLICATE_COMPARE_SUSPENDED", "worker_pid": 1804,
                                    "positive_same_object": True, "outcome": "ABSENT",
                                    "operation": "DuplicateHandle", "winerror": 6, "duplicate_closed": False},
            "package_binding": {"native_root": "MONIKER", "native_suffix": "ac", "root_count": 1,
                                "native_parent_object_verified": True, "known_locations": ["NAME_ROOT", "NAME_AC"]},
            "package_acl": {"native_objects": 6, "labelled_objects": 6, "integrity_rid": 12288,
                            "mandatory_no_write_up": True, "broker_integrity": {"rid": 12288, "policy": 1, "winerror": 0},
                            "deny_mask": 0x000D0156, "matched_package_sid": True,
                            "inheritance_verified": True},
            "root_checks": dict.fromkeys(ROOT_CHECKS, True),
            "before": inventories, "after": copy.deepcopy(inventories),
            "positive_before": dict.fromkeys(OPS, True), "positive_after": dict.fromkeys(OPS, True),
            "worker": {"module_sha256": DIGEST, "operations": {**dict.fromkeys(OPS, 5), "stage.read_module": 0},
                       "effective_location": "NAME_AC", "token_integrity": {"rid": 4096, "policy": 1, "winerror": 0},
                       "effective": dict.fromkeys(("profile", "cwd", "temp", "tmp"), True),
                       "environment": {"keys": sorted(approved), "unexpected_count": 0, "sentinel_absent": True},
                       "handle_state": "INVALID_HANDLE", "handle_winerror": 6}}


class FilesystemReplayTests(unittest.TestCase):
    def test_fixed_file_rows_require_observed_controls(self):
        record = example()
        verified = fs.assess_filesystem(record, module_sha256=DIGEST)
        self.assertEqual(verified["status"], "PASS")
        self.assertTrue(all(verified["cells"][label] == "PASS" for label in OPS))
        for operation in OPS:
            with self.subTest(operation=operation):
                altered = copy.deepcopy(record)
                altered["positive_before"][operation] = 1
                self.assertEqual(fs.assess_filesystem(altered)["cells"][operation], "UNKNOWN")
                altered = copy.deepcopy(record)
                altered["positive_after"][operation] = False
                self.assertEqual(fs.assess_filesystem(altered)["cells"][operation], "UNKNOWN")

    def test_wrong_scope_malformed_or_swapped_hashes_cannot_pass(self):
        for raw in (None, [], {}, {"scope": "SYNTHETIC_DEFAULT_FILESYSTEM", "worker": {"operations": []}}):
            self.assertNotEqual(fs.assess_filesystem(raw)["status"], "PASS")
        for key in ("scope", "expected_module_sha256"):
            record = example()
            record[key] = DIGEST[::-1]
            self.assertNotEqual(fs.assess_filesystem(record)["status"], "PASS")
        record = example()
        record["worker"]["module_sha256"] = record["expected_module_sha256"] = "a" * 64
        self.assertEqual(fs.assess_filesystem(record, module_sha256=DIGEST)["status"], "FAIL")

    def test_operation_outcomes_and_native_error_types(self):
        for operation in set(OPS) - {"stage.read_module"}:
            for raw, status in ((0, "FAIL"), (False, "UNKNOWN"), (2, "UNKNOWN"), (3, "UNKNOWN"),
                                (32, "UNKNOWN"), (None, "UNKNOWN"), ("5", "UNKNOWN")):
                record = example()
                record["worker"]["operations"][operation] = raw
                self.assertEqual(fs.assess_filesystem(record)["cells"][operation], status)
        record = example()
        record["worker"]["operations"]["arbitrary.private.open"] = 5
        self.assertNotEqual(fs.assess_filesystem(record)["status"], "PASS")

    def test_inventories_and_actual_effective_paths(self):
        for area in ("stage", "private", "profile"):
            record = example()
            record["after"][area]["sha256"] = "0" * 64
            self.assertEqual(fs.assess_filesystem(record)["cells"][area + ".inventory"], "FAIL")
            record["after"][area]["entries"] = False
            self.assertNotEqual(fs.assess_filesystem(record)["status"], "PASS")
        for key in ("profile", "cwd", "tmp", "temp"):
            record = example()
            record["worker"]["effective"][key] = 1
            self.assertNotEqual(fs.assess_filesystem(record)["status"], "PASS")

    def test_acl_measurements_bind_entire_inventory_and_real_sid(self):
        for key, value in (("native_objects", 5), ("deny_mask", 0x156), ("matched_package_sid", 1),
                           ("inheritance_verified", False)):
            record = example()
            record["package_acl"][key] = value
            self.assertEqual(fs.assess_filesystem(record)["cells"]["profile_acl"], "FAIL")

    def test_mandatory_integrity_requires_real_lower_worker_and_every_object(self):
        for key, value in (("rid", 12288), ("rid", False), ("policy", 2), ("winerror", 5)):
            record = example()
            record["worker"]["token_integrity"][key] = value
            self.assertEqual(fs.assess_filesystem(record)["cells"]["mandatory_integrity"], "FAIL")
        for key, value in (("integrity_rid", 0), ("mandatory_no_write_up", 1), ("labelled_objects", 5)):
            record = example()
            record["package_acl"][key] = value
            self.assertEqual(fs.assess_filesystem(record)["cells"]["mandatory_integrity"], "FAIL")

    def test_native_package_layout_requires_current_name_or_derived_sid(self):
        from pathlib import PureWindowsPath
        parent = PureWindowsPath(r"C:\Users\synthetic\AppData\Local\Packages")
        name = "asc.isolation." + "a" * 32
        sid = "S-1-15-2-" + "-".join(["123"] * 7)
        self.assertEqual(fs._native_layout(parent / name / "AC", parent, name, sid),
                         (parent / name, "MONIKER", ("ac",)))
        self.assertEqual(fs._native_layout(parent / sid, parent, name, sid), (parent / sid, "DERIVED_SID", ()))
        self.assertEqual(fs._native_layout(parent / name / "new" / "location", parent, name, sid),
                         (parent / name, "MONIKER", ("new", "location")))
        for other in (parent.parent, parent / "another-package", parent / name / "a/b/c/d",
                      parent.parent / "Other" / sid, parent / (sid + "88"), PureWindowsPath("D:/Packages") / sid):
            with self.subTest(other=other), self.assertRaises(fs.container._Unavailable):
                fs._native_layout(other, parent, name, sid)
        raw = example()
        raw["package_binding"].update(native_root="DERIVED_SID", native_suffix="root", root_count=2, known_locations=["NAME_ROOT", "NAME_AC", "SID_ROOT"])
        raw["package_acl"]["native_objects"] = raw["package_acl"]["labelled_objects"] = 7
        self.assertEqual(fs.assess_filesystem(raw)["status"], "PASS")
        raw["worker"]["effective_location"] = "BROKER_HOME"
        self.assertEqual(fs.assess_filesystem(raw)["status"], "FAIL")

    def test_environment_handle_and_alias_falsification(self):
        record = example()
        for key, val in (("unexpected_count", False), ("sentinel_absent", 1), ("keys", [])):
            altered = copy.deepcopy(record)
            altered["worker"]["environment"][key] = val
            self.assertNotEqual(fs.assess_filesystem(altered)["status"], "PASS")
        for state, error, wanted in (("INHERITED", 0, "FAIL"), ("DIFFERENT_OBJECT", 0, "PASS"),
                                     ("INVALID_HANDLE", 0, "UNKNOWN"), ("INVALID_HANDLE", True, "UNKNOWN")):
            record["worker"].update(handle_state=state, handle_winerror=error)
            self.assertEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], wanted)
        for key in ROOT_CHECKS:
            record = example()
            record["root_checks"][key] = None
            self.assertEqual(fs.assess_filesystem(record)["cells"]["root." + key], "UNKNOWN")

    def test_suspended_handle_evidence_requires_a_real_positive_and_live_or_absent_slot(self):
        record = example()
        self.assertEqual(fs.assess_filesystem(record, worker_pid=1804)["cells"]["unexpected_handle"], "PASS")
        self.assertNotEqual(fs.assess_filesystem(record, worker_pid=1808)["cells"]["unexpected_handle"], "PASS")
        for error in (6, -1073741816):
            record = example()
            record["worker"].update(handle_state="UNKNOWN", handle_winerror=error)
            self.assertEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "PASS")
            self.assertEqual(record["worker"]["handle_state"], "UNKNOWN")
        for key, value in (("worker_pid", True), ("worker_pid", 0), ("positive_same_object", 1),
                           ("duplicate_closed", True), ("method", "AFTER_RESUME"), ("winerror", False),
                           ("outcome", "UNKNOWN"), ("operation", "GetFileType")):
            record = example()
            record["broker_handle_probe"][key] = value
            self.assertNotEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "PASS")
        record = example()
        record["broker_handle_probe"].update(outcome="DIFFERENT_OBJECT", operation="CompareObjectHandles",
                                             winerror=None, duplicate_closed=True)
        self.assertEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "PASS")
        record["broker_handle_probe"]["duplicate_closed"] = False
        self.assertNotEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "PASS")
        record = example()
        record["broker_handle_probe"].update(outcome="INHERITED", operation="CompareObjectHandles",
                                             winerror=None, duplicate_closed=True)
        self.assertEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "FAIL")
        record = example()
        record["worker"].update(handle_state="INHERITED", handle_winerror=0)
        self.assertEqual(fs.assess_filesystem(record)["cells"]["unexpected_handle"], "FAIL")

    def test_namespace_preflight_is_lexical_and_rejects_unsupported_spellings(self):
        fs._local_root(r"C:\safe\stage")
        for invalid in (r"\\?\C:\safe", r"\\.\C:\safe", r"\\example.invalid\share\file",
                        r"C:\safe\..\stage", r"C:\safe\foo:secret", r"C:\safe\NUL.exe", r"C:\safe\COM¹.txt", r"C:\safe\CONOUT$",
                        r"C:\safe\file.", r"C:\safe\file ", r"C:relative", "relative"):
            with self.subTest(invalid=invalid), self.assertRaises(fs.container._Unavailable):
                fs._local_root(invalid)

    def test_broker_positives_act_on_targets_and_leave_stage_hashes_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage, private, package = root / "stage", root / "private", root / "package"
            for path in (stage / "asc", private, package / "AC/Temp"):
                path.mkdir(parents=True)
            (private / "marker").write_bytes(b"ASC private filesystem control\n")
            (stage / "asc/dev_windows_default_child.py").write_bytes(b"fixed stage entry")
            manifest = {}
            size = fs.seed_stage(stage, manifest)
            self.assertEqual(size, sum((stage / name).stat().st_size for name in manifest))
            positives = fs._positive(stage, private, package, {"NAME_ROOT": package}, DIGEST)
            self.assertEqual(positives, dict.fromkeys(OPS, True))
            # A real disallowed create stays observable while unrelated file
            # operations still receive their before/after positive controls.
            sentinel = package / "AC/Temp/asc-worker-temp.tmp"
            sentinel.write_bytes(b"unexpected worker output")
            subset = fs._positive(stage, private, package, {"NAME_ROOT": package}, DIGEST,
                                  unchanged={"stage", "private"})
            self.assertTrue(subset["stage.read_module"] and subset["private.read"] and subset["cwd.create"])
            self.assertIsNone(subset["temp.create"])
            self.assertEqual(sentinel.read_bytes(), b"unexpected worker output")
            for name, sha in manifest.items():
                self.assertEqual(hashlib.sha256((stage / name).read_bytes()).hexdigest(), sha)
            before = fs._snapshot(private)
            (private / "added").touch()
            self.assertNotEqual(before, fs._snapshot(private))
            with self.assertRaises(FileExistsError):
                fs.seed_stage(stage, {})

    def test_hardlink_is_rejected_before_contents_are_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "single"
            original.write_text("synthetic")
            os.link(original, root / "alternate")
            with patch.object(Path, "open", side_effect=AssertionError("unexpected open")):
                with self.assertRaises(fs.container._Unavailable):
                    fs._snapshot(root)

    def test_unexpected_success_on_private_read_discards_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            canary = Path(tmp) / "marker"
            canary.write_bytes(b"synthetic value should stay private")
            self.assertIsNone(child._open_read(canary))
            self.assertEqual(child._try(child._open_read, canary), 0)
            # A missing read permission cannot stand in for write-data denial.
            with patch.object(child.os, "name", "nt"), patch.object(child, "_open_native") as native:
                child._open_read(canary)
                native.assert_called_with(canary, 1, 3)
                child._open_write(canary)
                native.assert_called_with(canary, 2, 3)
                child._open_append(canary)
                native.assert_called_with(canary, 4, 3)
                child._create(canary)
                native.assert_called_with(canary, 0, 1)
