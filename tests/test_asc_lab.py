"""Synthetic controls for the offline test runner. No qualification or dependency acquisition."""
import copy
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import asc_lab as lab


def fixture(profile="sdk", blocked=False):
    rev="a"*40
    return dict(profile=profile, schema="ASC-LAB-PLAN-1", scope=lab.SCOPE,
                nonce="e"*32, runner=lab.digest(lab.read(Path(lab.__file__))),
                environment=dict(revision=rev, tree="b"*40, python_base="example"),
                steps=lab.commands(profile,rev), limits=lab.LIMITS, artifacts={},
                blockers=["missing dependency"] if blocked else [])


def instance(launch="one", start=4, outer="a"*64, inner="b"*64):
    return dict(supervisor=20, launch=launch, outer=outer, inner=inner,
                wrapper=dict(pid=21,parent=20,start=start),init=dict(pid=22,parent=21,start=start),
                child=dict(pid=2,parent=1,start=start,network_denials=3,
                           unprivileged=True,cpu=120,memory=1536*lab.MiB))


def verbose_log(names, skips=None):
    skips = skips or {}
    rows = []
    for name in names:
        outcome = f"skipped {skips[name]!r}" if name in skips else "ok"
        rows.append(f"{name.rsplit('.', 1)[1]} ({name}) ... {outcome}")
    status = f"OK (skipped={len(skips)})" if skips else "OK"
    return "\n".join([*rows, "", "-"*70, f"Ran {len(rows)} tests in 0.300s", "", status, ""]).encode()


class LaboratoryControls(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.out=self.home/"receipts"

    def test_approval_recomputes_commands_even_with_new_hash(self):
        spec=fixture()
        valid=lab.encode(spec)
        changed=copy.deepcopy(spec)
        changed["steps"][0]["command"]=["invalid"]
        bad=lab.encode(changed)
        with patch.object(lab,"proposal",return_value=spec):
            self.assertEqual(lab.authorize(valid,lab.digest(valid),None),spec)
            for raw,pin in ((valid,""),(valid,"0"*64),(bad,lab.digest(bad)),
                            (bad+b" ",lab.digest(bad+b" "))):
                with self.assertRaises(ValueError):
                    lab.authorize(raw,pin,None)

    def test_wrong_revision_and_unknown_profile(self):
        with patch.object(lab,"observe",return_value={"revision":"a"*40}):
            with self.assertRaisesRegex(ValueError,"revision"):
                lab.proposal("sdk","b"*40,None,"e"*32)
        with self.assertRaises(ValueError):
            lab.commands("remote","a"*40)

    def test_missing_or_altered_dependency(self):
        self.assertFalse(lab.inputs("symbolic",self.home,{"a.whl":"1"*64}))
        (self.home/"a.whl").write_bytes(b"mutated")
        with self.assertRaisesRegex(ValueError,"hash"):
            lab.inputs("symbolic",self.home,{"a.whl":"1"*64})

    def test_only_exact_pair_of_socket_refusals_matches_hold(self):
        errors="".join("ERROR: control ("+name+")\nPermissionError: [Errno 1] Operation not permitted\n"
                       for name in lab.BLOCKED_SOCKETS)
        raw=(errors+"Ran 2 tests in 1s\nFAILED (errors=2, skipped=0)\n").encode()
        self.assertEqual(lab.socket_hold(raw)["blocked"],list(lab.BLOCKED_SOCKETS))
        for mutation in (raw.replace(b"errors=2",b"errors=3"),raw.replace(b"Errno 1",b"Errno 2"),
                         raw.replace(b"windows_default_net",b"other"),raw+b"another error"):
            self.assertIsNone(lab.socket_hold(mutation))

    def test_plan_size_bound(self):
        p=self.home/"large"
        p.write_bytes(b"0"*17)
        with self.assertRaises(ValueError):
            lab.read(p,16)

    def test_repeated_pid_and_cross_namespace(self):
        known=set()
        lab.check_identity(instance(),"one",known)
        lab.check_identity(instance("two",start=6),"two",known)
        lab.check_identity(instance("three",inner="c"*64),"three",known)
        with self.assertRaisesRegex(ValueError,"replayed"):
            lab.check_identity(instance("four"),"four",known)
        row=instance("five")
        row["init"]["pid"]=901
        row["child"].pop("start")
        with self.assertRaises((ValueError,KeyError)):
            lab.check_identity(row,"five",known)
        with self.assertRaisesRegex(ValueError,"registration"):
            lab.check_identity(instance(),"miss",known)

    def test_identity_enforces_parent_and_resource_limits(self):
        for target,key,value in (("wrapper","parent",3),("child","memory",2**40),
                                 ("child","cpu",600),("child","network_denials",1)):
            row=instance()
            row[target][key]=value
            with self.assertRaises(ValueError):
                lab.check_identity(row,"one",set())

    def test_no_success_if_recovery_control_absent(self):
        synthetic=b'{"network_denials":3}\nRan 21 tests in 1s\nOK\n'
        with self.assertRaisesRegex(ValueError,"coverage"):
            lab.summary_for({"command":["unittest"],"name":"dev_worker"},b"",synthetic,{},lab.BASE)

    def simulate(self,plan,launch):
        with patch.object(lab.os,"geteuid",return_value=1000,create=True), \
             patch.object(lab.os,"getuid",return_value=1000,create=True), \
             patch.object(lab.sys,"platform","linux"), \
             patch.object(lab,"memory",return_value={}), \
             patch.object(lab,"materialize",return_value="example"), \
             patch.object(lab,"launch",side_effect=launch), \
             patch.object(lab.tempfile,"TemporaryDirectory",side_effect=self.temporary):
            return lab.execute(self.out,plan,lab.digest(lab.encode(plan)),None)

    temporary=staticmethod(lambda **kw: _temporary())

    def test_missing_dependencies_are_not_run(self):
        plan=fixture(blocked=True)
        report,anchor=self.simulate(plan,AssertionError())
        self.assertEqual(report["status"],"NOT_RUN")
        self.assertEqual(lab.verify(self.out,anchor)[1],report)

    def test_interruption_and_no_overwrite(self):
        plan=fixture()
        report,anchor=self.simulate(plan,KeyboardInterrupt())
        self.assertEqual(report["reason"],"INTERRUPTED")
        self.assertTrue(report["clean"])
        with self.assertRaises(FileExistsError):
            self.simulate(plan,AssertionError())
        self.assertEqual(lab.verify(self.out,anchor)[1],report)

    def test_preserve_failures_and_minimize_export(self):
        plan=fixture()
        def fail(*args):
            return (dict(exit=1,name="installation",reason="COMMAND_FAILED",cleanup=True),
                    [b"private path",b"diagnostic"])
        report,anchor=self.simulate(plan,fail)
        self.assertEqual(report["status"],"FAIL")
        actual=lab.verify(self.out,anchor)
        share=lab.encode(lab.export(*actual,anchor))
        for token in (b"private",b"diagnostic",b"pid",b"command",b"memory"):
            self.assertNotIn(token,share)
        with self.assertRaises(ValueError):
            lab.verify(self.out,"0"*64)
        (self.out/"00.err").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"hash"):
            lab.verify(self.out,anchor)

    def test_report_and_plan_substitution(self):
        report,anchor=self.simulate(fixture("inventory"),AssertionError())
        self.assertEqual(report["status"],"PASS")
        self.assertEqual(lab.verify(self.out,anchor)[1],report)
        (self.out/"plan.json").write_bytes(lab.encode(fixture()))
        with self.assertRaises(ValueError):
            lab.verify(self.out,anchor)
        (self.out/"report.json").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError,"anchor"):
            lab.verify(self.out,anchor)

    @unittest.skipUnless(sys.platform=="linux","Linux process controls")
    def test_wall_output_and_process_cleanup(self):
        # The fixtures do no I/O except a synthetic byte string and local sleep.
        for program,exc,limit in (("import time; time.sleep(3)",TimeoutError,.02),
                                  ("print('X'*2048)",OverflowError,3)):
            p=sp.Popen([sys.executable,"-I","-B","-S","-c",program],stdin=sp.DEVNULL,
                       env={},stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True)
            try:
                with self.assertRaises(exc):
                    lab.collect(p,time.monotonic()+limit,[bytearray(),bytearray()],128)
            finally:
                self.assertTrue(lab.close_group(p))


    def test_local_intent(self):
        lab.loopback_intent(lab.NET,True)
        lab.loopback_intent(lab.OFFLINE,False)
        for profile in lab.PROFILES:
            with self.assertRaises(ValueError):
                lab.loopback_intent(profile,profile!=lab.NET)

    def test_scope_separation(self):
        for profile in (lab.OFFLINE,lab.NET):
            steps=lab.commands(profile,lab.BASE)
            self.assertEqual(steps[-1]["name"],profile)
            self.assertEqual(steps[-1]["evidence"],["schedule.json"])
        self.assertEqual(lab.commands("foundation",lab.BASE)[-1]["name"],"*")
        self.assertEqual(lab.commands("sdk",lab.BASE)[-1]["name"],"dev_worker")
        self.assertNotEqual(lab.loopback_filter(),lab.network_filter())

    def test_coverage_rejects_overlap_or_loss(self):
        base=["test_a.A.test_a",*lab.LOCAL_TESTS]
        with patch.object(lab,"PREVIOUS",lab.inventory_digest(base)):
            valid=base+sorted(lab.ADDED)
            offline,local=lab.partition(valid)
            self.assertFalse(set(offline)&set(local))
            self.assertEqual(sorted(valid),sorted(offline+local))
            for invalid in [valid[1:],valid+["other"],valid[:-1],valid+valid[:1]]:
                with self.assertRaises(ValueError):
                    lab.partition(invalid)

    def test_coverage_requires_both(self):
        a,b=fixture(lab.OFFLINE),fixture(lab.NET)
        tests={"tests":22,"skip":2,"deferred":sorted(lab.LOCAL_TESTS)}
        first=(a,dict(status="PASS",steps=[dict(results=tests)]))
        second=dict(status="HOLD",steps=[])
        self.assertEqual(lab.reconcile(first,(b,second))["coverage"],"HOLD")
        final={"tests":4,"skip":0,"executed_sha256":lab.inventory_digest(lab.LOCAL_TESTS)}
        second.update(status="PASS",steps=[dict(results=final)])
        self.assertFalse(lab.reconcile(first,(b,second))["pending"])
        final["skip"]=1
        with self.assertRaises(ValueError):
            lab.reconcile(first,(b,second))
        b["environment"]["tree"]="d"*40
        with self.assertRaisesRegex(ValueError,"different profiles"):
            lab.reconcile(first,(b,second))

    def test_no_host_network_fallback(self):
        with patch.object(lab,"binaries",return_value=[]),patch.object(lab.os,"stat",return_value=type(
                "Net",(),{"st_ino":21})()),patch.object(lab.Path,"resolve",lambda path:path):
            for profile in (lab.NET,lab.OFFLINE):
                cmd=lab.wrap(self.home,profile,["first"],3,4,5)
                self.assertEqual("--unshare-net" in cmd,profile==lab.NET)
                self.assertIn("--seccomp",cmd)
                self.assertEqual(cmd[-2],"21" if profile==lab.NET else "DENY")

    def test_fragmented_handshake(self):
        with patch.object(lab.select,"select",return_value=([9],[],[])), \
             patch.object(lab.os,"read",side_effect=[b'{"child-pid":',b'7, "pid-namespace":',b'42}']):
            self.assertEqual(lab.handshake(9,time.monotonic()+5)["child-pid"],7)

    def test_malformed_handshake(self):
        for data in [[b" ",b""],[b"["*4096],[b'{"child-pid":true,"pid-namespace":42}']]:
            with patch.object(lab.select,"select",return_value=([9],[],[])), \
                 patch.object(lab.os,"read",side_effect=data),self.assertRaises((ValueError,RecursionError)):
                lab.handshake(9,time.monotonic()+5)
        with patch.object(lab.select,"select",return_value=([],[],[])),self.assertRaises(TimeoutError):
            lab.handshake(9,time.monotonic()+5)

    def test_startup_stages(self):
        row=dict(started_ns=1,wall_ns=7,trace={})
        label=lambda b:lab.milestones(row,b)["last_confirmed"]
        self.assertEqual(label(b""),"NO_PROCESS_CREATION_CONFIRMED")
        row["trace"]["created"]=2
        self.assertEqual(label(b""),"ISOLATION_SETUP")
        row["trace"].update(isolation=3,released=4)
        self.assertEqual(label(b""),"BEFORE_VERIFIED_ENTRY")
        obs=b'{"guard_ns":5}\n'
        self.assertEqual(label(obs),"GUARD_PASSED_BEFORE_INTERPRETER_OBSERVATION")
        obs+=b"ASC-LAB interpreter 6\n"
        self.assertEqual(label(obs),"INTERPRETER_STARTED")
        self.assertEqual(label(obs+b"ASC-LAB script 7\nASC-LAB work 8\n"),"MATHEMATICAL_EXECUTION")
        partial=obs+b"ASC-LAB script 7\ntest_one ... "
        self.assertEqual(label(partial+b"ASC-LAB work 8\n"),"PROGRAM_ENTRY")
        self.assertEqual(label(partial+b"\nASC-LAB work 8\n"),"MATHEMATICAL_EXECUTION")

    def test_startup_misordering(self):
        row=dict(started_ns=1,wall_ns=7,trace=dict(created=2,isolation=3,released=4))
        for raw in (b'{"guard_ns":3}\n',b'{"guard_ns":90}\n',b'{"guard_ns":6}\nASC-LAB work 8\n'):
            with self.assertRaises(ValueError):
                lab.milestones(row,raw)

    def test_split_result_binding(self):
        schedule=dict(profile=lab.NET,selected=sorted(lab.LOCAL_TESTS),deferred=[])
        log=verbose_log(schedule["selected"])
        self.assertEqual(lab.split_result(lab.NET,log,lab.encode(schedule))["passed"],4)
        err=b'{"network_denials":3}\nwarning: unrelated Git diagnostic\n'
        records={"schedule.json":lab.encode(schedule)}
        summary=lab.summary_for({"name":lab.NET},log,err,records,lab.BASE)
        self.assertEqual(summary["passed"],4)
        with self.assertRaises(ValueError):
            lab.summary_for({"name":lab.NET},err,log,records,lab.BASE)
        with self.assertRaises(ValueError):
            lab.split_result(lab.NET,log.replace(b"ok",b"ERROR"),lab.encode(schedule))
        schedule["selected"]=schedule["selected"][1:]
        with self.assertRaises(ValueError):
            lab.split_result(lab.NET,log,lab.encode(schedule))

    def parse_network(self, log):
        schedule = dict(profile=lab.NET, selected=sorted(lab.LOCAL_TESTS), deferred=[])
        return lab.split_result(lab.NET, log, lab.encode(schedule))

    def test_result_method_and_coverage(self):
        names = sorted(lab.LOCAL_TESTS)
        log = verbose_log(names)
        for bad in (
            log.replace(b"test_", b"test_wrong_", 1),
            verbose_log(names[1:]),
            verbose_log(names + names[:1]),
            verbose_log(names[1:] + names[1:2]),
            verbose_log(names[:-1] + ["test_other.Case.test_extra"]),
            log.split(b"\n", 1)[1],
        ):
            with self.subTest(row=bad[:50]), self.assertRaises(ValueError):
                self.parse_network(bad)

    def test_result_framing_and_diagnostics(self):
        log = verbose_log(sorted(lab.LOCAL_TESTS))
        self.assertEqual(self.parse_network(log.replace(b"\n", b"\r\n"))["passed"], 4)
        for bad in (
            b"test_broken (?!) ... ok\n" + log,
            b"diagnostic\n" + log,
            log.replace(b" ... ok", b" ... ok\nwarning", 1),
            log.replace(b" ... ok", b" ... ok\r", 1),
            log.replace(b" ... ok", b" ... ok\x00", 1),
            log.replace(b" ... ok", b" ... ok\xff", 1),
            log.replace(b"-"*70, b"-"*69),
            log + b"\n", log + b"warning\n", log[:-1],
        ):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                self.parse_network(bad)

    def test_result_summary_and_status(self):
        log = verbose_log(sorted(lab.LOCAL_TESTS))
        for bad in (
            b"Ran 4 tests in 0.300s\n" + log, log + log,
            log.replace(b"Ran 4", b"Ran 3"),
            log.replace(b"0.300s", b"NaNs"),
            log.replace(b"0.300s", b"241.000s"),
            log.replace(b"OK", b"OK (skipped=0)"),
            log.replace(b"OK", b"OK (skipped=1)"),
            log.replace(b"OK", b"FAILED (errors=1)\nOK"),
            log.replace(b"OK", b"OK\nOK"),
            *(log.replace(b" ... ok", b" ... " + status, 1) for status in
              (b"FAIL", b"ERROR", b"unexpected success", b"expected failure", b"unknown", b"ok ")),
        ):
            with self.subTest(trailer=bad[-50:]), self.assertRaises(ValueError):
                self.parse_network(bad)

    def test_result_skip_authority(self):
        names = sorted(lab.LOCAL_TESTS)
        eligible = "test_windows_default_net.DefaultNetworkTests." \
                   "test_native_or_mapped_filter_ids_require_controller_endpoint_and_same_window"
        reason = "native and dual-stack IPv6 loopback required for this control"
        valid = verbose_log(names, {eligible: reason})
        result = self.parse_network(valid)
        self.assertEqual((result["passed"], result["skip"], result["skip_reasons"]),
                         (3, 1, {eligible: reason}))
        self.assertEqual(result["passed_sha256"], lab.inventory_digest(set(names)-{eligible}))
        for bad in (
            verbose_log(names, {lab.BLOCKED_SOCKETS[0]: reason}),
            verbose_log(names, {eligible: "fabricated"}),
            valid.replace(reason.encode(), b""),
            valid.replace(b"skipped '", b"skipped "),
            valid.replace(b" (skipped=1)", b""),
        ):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                self.parse_network(bad)
        mandatory = lab.OFFLINE_SKIPS
        self.assertEqual(len(mandatory), 26)
        symlink = "test_indexed_science_archive.IndexedArchiveTests.test_symlinked_capture_refused_before_read"
        offline = sorted([*mandatory, symlink, "test_example.Case.test_one"])
        optional = lab.OPTIONAL_SKIPS[lab.OFFLINE]
        expected = {**mandatory, symlink: "symlinks unavailable"}
        self.assertEqual(lab.verbose_results(verbose_log(offline, expected), mandatory, optional),
                         (offline, expected))
        missing = dict(mandatory)
        missing.pop(next(iter(missing)))
        for skips in (missing, dict(mandatory, **{symlink: "Windows PowerShell required"})):
            with self.assertRaises(ValueError):
                lab.verbose_results(verbose_log(offline, skips), mandatory, optional)


_temporary=tempfile.TemporaryDirectory
