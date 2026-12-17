"""Cross-branch registration controls. Discovery collects identities without executing cases."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import asc_lab as lab
from tools.validate_r46 import read_records, validate_records

ROOT = Path(__file__).resolve().parents[1]


def leaves(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from leaves(test)
        else:
            yield test.id()


class RegisteredInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = unittest.TestLoader()
        cls.names = list(leaves(loader.discover(str(ROOT / "tests"))))
        if loader.errors:
            raise ValueError(loader.errors)

    def test_repository_discovery(self):
        offline, network = lab.partition(self.names)
        self.assertEqual((len(self.names), len(offline), len(network)), (810, 806, 4))
        self.assertEqual(lab.inventory_digest(offline),
                         "440c87ab4de768d5c285291ef9ee570d144aa3f96499b672663eb486f5f0a7e3")
        a03 = set(offline) - lab.A04
        self.assertEqual(len(a03), 800)
        self.assertEqual(lab.inventory_digest(a03),
                         "5eeb96d02ffb4e05406198b801ba5fb5799b50ec307ada2971d765af396f76d3")
        reviewed = a03 - lab.A03
        self.assertEqual(len(reviewed), 790)
        self.assertEqual(lab.inventory_digest(reviewed),
                         "def4f69ef970ca8935531c30163e0120d8dd2b2e18dae51a1da91a535bd99ec3")
        self.assertEqual(lab.inventory_digest(network),
                         "aa710da161638982b60f298a10d691a882ac7a8c1d19149085ad6f58c9895261")
        previous = [n for n in reviewed if not n.startswith("test_lab_inventory.")]
        self.assertEqual(lab.inventory_digest(previous),
                         "4bd368c1127ceb7c7c15c7643345e2322376fd66424c3ad4eb79e90ae00f4859")
        self.assertEqual(lab.PREVIOUS,
                         "bf5124520a8114b7dba425a702e4d961e4b8137b1a05ebaab8e479f7413e516f")

    def test_exact_membership(self):
        names = self.names
        preview = [n for n in names if n.startswith("test_review_examples.")]
        self.assertEqual(len(preview), 6)
        for bad in [names[1:], names + ["unexpected"], names + names[:1],
                    ["renamed"] + names[1:], [names[0] + "\n" + names[1]] + names[2:]]:
            with self.assertRaises(ValueError):
                lab.partition(bad)
        for item in preview + list(lab.LOCAL_TESTS):
            with self.subTest(omitted=item), self.assertRaises(ValueError):
                lab.partition([n for n in names if n != item])
        with patch.object(lab, "LOCAL_TESTS", (*lab.LOCAL_TESTS[1:], preview[0])):
            with self.assertRaisesRegex(ValueError, "network enrollment"):
                lab.partition(names)

    def test_schedule_binding(self):
        names, network = lab.partition(self.names)
        schedule = dict(profile=lab.OFFLINE, selected=names, deferred=network)
        rows = []
        for name in names:
            status = f"skipped {lab.OFFLINE_SKIPS[name]!r}" if name in lab.OFFLINE_SKIPS else "ok"
            rows.append(f"{name.rsplit('.', 1)[1]} ({name}) ... {status}\n")
        log = ("".join(rows) + "\n" + "-" * 70 +
               "\nRan 806 tests in 0.100s\n\nOK (skipped=26)\n").encode()
        self.assertEqual(lab.split_result(lab.OFFLINE, log, lab.encode(schedule))["tests"], 806)
        for change in [dict(selected=names[:-1]), dict(selected=names[::-1]),
                       dict(deferred=[]), dict(profile=lab.NET), dict(extra=1),
                       dict(selected=names[1:]+network[:1], deferred=network[1:]+names[:1])]:
            with self.assertRaises(ValueError):
                lab.split_result(lab.OFFLINE, log, lab.encode({**schedule, **change}))
        with self.assertRaises(ValueError):
            lab.split_result(lab.OFFLINE, log.replace(names[0].encode(), names[1].encode(), 1),
                             lab.encode(schedule))

    def test_cross_run_identity(self):
        plan = dict(profile=lab.OFFLINE, runner="a"*64, environment=dict(
            revision="b"*40, tree="c"*40, python_base="d"*64))
        result = dict(status="PASS", steps=[dict(results=dict(
            tests=806, skip=0, deferred=sorted(lab.LOCAL_TESTS)))])
        for field in ("runner", "revision", "tree", "python_base"):
            peer = deepcopy(plan)
            peer["profile"] = lab.NET
            (peer if field == "runner" else peer["environment"])[field] = "e"*64
            with self.assertRaisesRegex(ValueError, "different profiles"):
                lab.reconcile((plan, result), (peer, {"status":"HOLD"}))

    def test_active_records(self):
        records = read_records(ROOT)
        validate_records(records)
        for path, value in [
            (("resumption","checkpoint_id"), "earlier"),
            (("workspace_construction","next_action"), "Review R45"),
            (("scientific_roadmap","supplementary_roadmaps",0,"checkpoint"), "earlier"),
            (("tasks","tasks",10,"progress"), "R45, laboratory and larger shapes remain under review."),
            (("r46_integration","findings","REV-R46-003"), "CLOSED"),
            (("r46_integration","findings","REV-R46-001"), "CLOSED"),
            (("r46_integration","findings","REV-R46-002"), "CLOSED"),
            (("r46_integration","laboratory","total"), 794),
            (("statistical_roadmap","active_packet"), "prior"),
            (("r46_integration","previous_manager_checkpoint"), "ASC-MGR-R46-A01"),
            (("r46_integration","integrated_status"), "ACCEPTED"),
            (("r46_integration","main_inventory","remainder"), 751),
            (("r46_integration","holds"), []),
            (("documentation","publication"), "PUBLISHED"),
            (("r46_integration","readiness_ms"), 3001)]:
            mutated = deepcopy(records)
            cursor = mutated
            for key in path[:-1]:
                cursor = cursor[key]
            cursor[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_records(mutated)
