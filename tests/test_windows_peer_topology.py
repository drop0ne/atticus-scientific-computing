"""Bounded offline-lab discovery and redaction contracts."""
import json
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from asc import dev_windows_peer_topology as topology


class PeerTopologyTests(unittest.TestCase):
    def native(self, side="Host"):
        checks = topology._NETWORK_CHECKS | (topology._HOST_CHECKS if side == "Host" else set())
        return {"status": "PASS", "reason": "VERIFIED_LOCAL_TOPOLOGY",
                "checks": dict.fromkeys(checks, True),
                "vm_id": "ea32f605-e27c-4711-9588-f128a43c8a7b" if side == "Host" else None}

    def test_host_control_identifier_is_local_only(self):
        row = self.native()
        self.assertEqual(topology._decode(json.dumps(row).encode(), "Host"), row)
        public = topology.public_topology(row)
        self.assertNotIn("vm_id", public)
        self.assertNotIn(row["vm_id"], json.dumps(public))
        guest = self.native("Guest")
        self.assertEqual(topology._decode(json.dumps(guest).encode(), "Guest"), guest)

    def test_every_positive_check_is_required(self):
        for side in ("Host", "Guest"):
            for key in self.native(side)["checks"]:
                with self.subTest(side=side, fact=key):
                    row = self.native(side)
                    del row["checks"][key]
                    with self.assertRaises(ValueError):
                        topology._decode(json.dumps(row).encode(), side)

    def test_nat_forwarding_source_route_and_extra_nic_fail_closed(self):
        for key in ("no_nat", "forwarding_disabled", "no_default_route", "only_local_routes",
                    "direct_v4_peer_route", "direct_v6_peer_route", "exclusive_switch_members", "single_up_adapter"):
            with self.subTest(key=key):
                row = self.native()
                row["checks"][key] = False
                with self.assertRaises(ValueError):
                    topology._decode(json.dumps(row).encode(), "Host")
                row.update(status="NOT_RUN", reason="FIXTURE_REQUIREMENT_UNMET", vm_id=None)
                self.assertEqual(topology._decode(json.dumps(row).encode(), "Host"), row)

    def test_no_guessed_identity_or_private_keys(self):
        row = self.native()
        for value in (None, "", "0"*32, "00000000-0000-0000-0000-000000000000", "name"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                topology._decode(json.dumps(row | {"vm_id": value}).encode(), "Host")
        with self.assertRaises(ValueError):
            topology._decode(json.dumps(row | {"interface_name": "example"}).encode(), "Host")
        with self.assertRaises(ValueError):
            topology._decode(json.dumps(self.native("Guest") | {"vm_id": row["vm_id"]}).encode(), "Guest")
        with self.assertRaises(ValueError):
            topology._decode(b"x"*4097, "Guest")

    def test_native_errors_and_bounded_execution(self):
        with mock.patch.object(topology.sys, "platform", "win32"), \
                mock.patch.object(topology, "_windows_powershell", return_value=Path("reviewed-powershell.exe")), \
                mock.patch.object(subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, b'{"raw_unexpected":"secret"}')
            row = topology.observe_peer_topology()
            self.assertEqual(row["reason"], "NATIVE_QUERY_UNAVAILABLE")
            self.assertNotIn("secret", json.dumps(row))
            self.assertEqual(run.call_args.kwargs["timeout"], 20)
            self.assertEqual(run.call_args.args[0][-2:], ["-Side", "Host"])
            run.side_effect = subprocess.TimeoutExpired([],20)
            self.assertEqual(topology.observe_guest_topology()["reason"], "NATIVE_QUERY_TIMEOUT")

    def test_non_windows_has_no_native_queries(self):
        with mock.patch.object(topology.sys, "platform", "linux"), mock.patch.object(subprocess, "run") as run:
            self.assertEqual(topology.observe_peer_topology()["status"], "NOT_RUN")
            self.assertEqual(topology.observe_guest_topology()["status"], "NOT_RUN")
            run.assert_not_called()

    @unittest.skipUnless(topology.sys.platform == "win32", "Windows PowerShell required")
    def test_native_script_assesses_synthetic_hyperv_and_routes(self):
        fixture = Path(__file__).with_name("fixtures") / "windows_peer_topology.ps1"
        result = subprocess.run([str(topology._windows_powershell()), "-NoLogo", "-NoProfile", "-NonInteractive",
                                 "-File", str(fixture), "-Verifier", str(topology._SCRIPT)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30, check=True)
        rows = result.stdout.splitlines()
        self.assertEqual(len(rows), 7)
        self.assertEqual(topology._decode(rows[0], "Host")["status"], "PASS")
        self.assertEqual(topology._decode(rows[1], "Guest")["status"], "PASS")
        checks = ("exclusive_switch_members", "no_default_route", "only_local_routes", "direct_v4_peer_route", "no_nat")
        for raw, check in zip(rows[2:], checks):
            with self.subTest(check=check):
                observed = topology._decode(raw, "Host")
                self.assertEqual(observed["status"], "NOT_RUN")
                self.assertIs(observed["checks"][check], False)
                self.assertIsNone(observed["vm_id"])
