"""Portable calibration rule and teardown checks. Native measurements run separately."""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

from asc import dev_windows_control_filter as rules


class _Engine:
    def __init__(self, second_add_fails=False, retain=False):
        self.storage = {}
        self.events = []
        self.second_add_fails = second_add_fails
        self.retain = retain
        self.app_id = b"disposable-test-app"
        self.backing = ct.create_string_buffer(self.app_id)
        self.blob = rules._Blob(len(self.app_id), ct.addressof(self.backing))

    def open(self, dynamic):
        self.events.append(("open", dynamic))
        return "writer" if dynamic else "observer"

    def close(self, handle):
        self.events.append(("close", handle))

    @contextmanager
    def app(self, exe):
        yield ct.addressof(self.blob), self.app_id

    def add(self, handle, rule):
        assert handle == "writer"
        if self.storage and self.second_add_fails:
            raise rules.ControlFilterError("FILTER_ADD", 5)
        filter_id = len(self.storage) + 81
        rule.id = filter_id
        self.storage[filter_id] = rule
        self.events.append(("add", filter_id))
        return filter_id

    @contextmanager
    def read(self, handle, filter_id):
        assert handle == "observer"
        self.events.append(("read", filter_id))
        yield self.storage.get(filter_id)

    def delete(self, handle, filter_id):
        assert handle == "writer"
        self.events.append(("delete", filter_id))
        if not self.retain:
            del self.storage[filter_id]


def _evidence():
    return {"filters": {label: {"filter_id": None, "readback_verified": False, "removal_verified": False}
                        for label in ("tcp", "udp")}, "session_closed": False, "cleanup_verified": False}


class ControlFilterTests(unittest.TestCase):
    def test_x64_sdk_layout_and_four_exact_conditions(self):
        if ct.sizeof(ct.c_void_p) != 8:
            self.skipTest("Windows x64 ABI")
        self.assertEqual((ct.sizeof(rules._Session), ct.sizeof(rules._Filter), rules._Filter.id.offset,
                          rules._Filter.conditions.offset, ct.sizeof(rules._Condition)), (72, 200, 176, 120, 40))
        api = _Engine()
        for protocol in (6, 17):
            r = rules._make_filter(ct.addressof(api.blob), protocol, 45021)
            r.id = 123
            self.assertTrue(rules._matches(r, 123, api.app_id, protocol, 45021))
            for changed in ((124, api.app_id, protocol, 45021), (123, b"other", protocol, 45021),
                            (123, api.app_id, 33, 45021), (123, api.app_id, protocol, 45020)):
                self.assertFalse(rules._matches(r, *changed))
            r.conditions[2].value.value.uint32 = 0
            self.assertFalse(rules._matches(r, 123, api.app_id, protocol, 45021))
            r.conditions[2].value.value.uint32 = rules._LOOPBACK
            r.conditions[0].match = 1
            self.assertFalse(rules._matches(r, 123, api.app_id, protocol, 45021))

    def test_canonical_temp_alias_exact_manifest_and_single_link(self):
        with tempfile.TemporaryDirectory() as temp:
            outer = Path(temp)
            base = outer / "real"
            directory = base / "asc-cpython-ab23xy_z"
            directory.mkdir(parents=True)
            exe = directory / "python.exe"
            exe.write_bytes(b"fixed staged bytes")
            manifest = {"python.exe": hashlib.sha256(exe.read_bytes()).hexdigest(), "asc/dev_windows_block_child.py": "fixture"}
            identity = {"files_sha256": manifest, "pre_launch_readback": True, "post_run_readback": False,
                        "package_sid_matched": True}
            def record(d):
                return rules.staging.StagedPython(d / "python.exe", d / "asc/dev_windows_python_child.py", identity)
            with patch.object(rules.tempfile, "gettempdir", return_value=str(base)):
                self.assertEqual(rules._stage_exe(record(directory)), exe.resolve())
                os.link(exe, outer / "second-link")
                with self.assertRaisesRegex(rules.ControlFilterError, "STAGE_FILE_LINK_COUNT"):
                    rules._stage_exe(record(directory))
                (outer / "second-link").unlink()
                alias = outer / "parent-alias"
                try:
                    alias.symlink_to(base, target_is_directory=True)
                except OSError:
                    # Windows software may lack symbolic-link creation privilege.
                    return
                self.assertEqual(rules._stage_exe(record(alias / directory.name)), exe.resolve())
                inside_alias = base / "asc-cpython-alias000"
                inside_alias.symlink_to(directory, target_is_directory=True)
                with self.assertRaisesRegex(rules.ControlFilterError, "STAGE_REPARSE_POINT"):
                    rules._stage_exe(record(inside_alias))

    def test_worker_filter_requires_both_host_job_guard_and_exact_active_audit(self):
        with (patch.object(rules, "hosted_worker_filter_allowed", return_value=False),
              patch.object(rules, "_Native", side_effect=AssertionError("BFE touched"))):
            with self.assertRaisesRegex(rules.ControlFilterError, "FILTER_HOST_UNAVAILABLE"):
                with rules.controlled_worker_loopback(None, None, None, {}):
                    self.fail("Wrong host admitted")
        with (patch.object(rules, "hosted_worker_filter_allowed", return_value=True),
              patch("asc.dev_windows_telemetry_status._read_audit", side_effect=lambda row: row.update(
                  native_status=0, subcategory_matched=True, failure_auditing_enabled=False)),
              patch.object(rules, "_Native", side_effect=AssertionError("BFE touched"))):
            with self.assertRaisesRegex(rules.ControlFilterError, "FILTER_AUDIT_UNAVAILABLE"):
                with rules.controlled_worker_loopback(None, None, None, {}):
                    self.fail("Inactive audit admitted")

    def test_genuine_worker_target_rejects_control_child_and_modified_math(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, stage = root / "checkout", root / "stage"
            hashes = {}
            files = ("python.exe", "asc/dev_windows_python_child.py", "asc/dev_arithmetic.py")
            for name in (*files, "python314._pth"):
                for folder in (source, stage):
                    path = folder / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(name.encode("ascii"))
                hashes[name] = hashlib.sha256(name.encode("ascii")).hexdigest()
            encoded = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
            identity = {"files_sha256": hashes, "manifest_sha256": hashlib.sha256(encoded).hexdigest()}
            specimen = rules.staging.StagedPython(stage / "python.exe", stage / files[1], identity)
            with patch.object(rules.staging, "_sources", return_value=[(source, name) for name in files]):
                target = rules._worker_target(specimen, (45001, 45002))
                self.assertEqual((target["child_sha256"], target["backend_sha256"]), (hashes[files[1]], hashes[files[2]]))
                self.assertEqual((target["tcp_dest_port"], target["udp_dest_port"]), (45001, 45002))
                hashes["asc/dev_windows_block_child.py"] = "0" * 64
                with self.assertRaisesRegex(rules.ControlFilterError, "STAGE_NETWORK_MANIFEST"):
                    rules._worker_target(specimen, (45001, 45002))
                del hashes["asc/dev_windows_block_child.py"]
                (source / files[2]).write_bytes(b"a substituted backend")
                with self.assertRaisesRegex(rules.ControlFilterError, "STAGE_ARITHMETIC_SOURCE_DIGEST"):
                    rules._worker_target(specimen, (45001, 45002))

    def test_rejects_missing_listen_and_non_loopback_targets(self):
        with socket.socket() as tcp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            tcp.bind(("127.0.0.1", 0))
            udp.bind(("127.0.0.1", 0))
            with self.assertRaisesRegex(rules.ControlFilterError, "CALIBRATION_LISTENER"):
                rules._ports(tcp, udp)
            tcp.listen(1)
            self.assertEqual(rules._ports(tcp, udp), (tcp.getsockname()[1], udp.getsockname()[1]))
            wrong = Mock(spec=socket.socket, family=socket.AF_INET, type=socket.SOCK_DGRAM)
            wrong.getsockname.return_value = ("192.0.2.1", 45022)
            with self.assertRaisesRegex(rules.ControlFilterError, "CALIBRATION_ENDPOINT"):
                rules._ports(tcp, wrong)

    def test_context_exception_still_removes_both_through_observer(self):
        api, evidence = _Engine(), _evidence()
        with self.assertRaisesRegex(RuntimeError, "test body failure"):
            with rules._installed(api, None, (45020, 45021), evidence):
                self.assertEqual(evidence["status"], "ACTIVE")
                self.assertTrue(all(row["readback_verified"] for row in evidence["filters"].values()))
                raise RuntimeError("test body failure")
        self.assertEqual(evidence["status"], "REMOVED")
        self.assertTrue(evidence["cleanup_verified"])
        self.assertEqual(api.events[-4:], [("close", "writer"), ("read", 81), ("read", 82), ("close", "observer")])

    def test_partial_install_removes_only_successfully_created_rule(self):
        api, evidence = _Engine(second_add_fails=True), _evidence()
        with self.assertRaisesRegex(rules.ControlFilterError, "FILTER_ADD"):
            with rules._installed(api, None, (45020, 45021), evidence):
                self.fail("Must not execute with a partially installed control")
        self.assertTrue(evidence["session_closed"] and evidence["cleanup_verified"])
        self.assertEqual(evidence["filters"]["tcp"], {"filter_id": 81, "readback_verified": True,
                                                     "removal_verified": True})
        self.assertIsNone(evidence["filters"]["udp"]["filter_id"])
        self.assertFalse(evidence["filters"]["udp"]["removal_verified"])
        self.assertFalse(api.storage)

    def test_present_after_close_is_cleanup_failure(self):
        api, evidence = _Engine(retain=True), _evidence()
        with self.assertRaisesRegex(rules.ControlFilterError, "FILTER_STILL_PRESENT"):
            with rules._installed(api, None, (45020, 45021), evidence):
                pass
        self.assertFalse(evidence["cleanup_verified"])
        self.assertEqual(evidence["status"], "CLEANUP_FAILED")
        self.assertFalse(any(row["removal_verified"] for row in evidence["filters"].values()))
