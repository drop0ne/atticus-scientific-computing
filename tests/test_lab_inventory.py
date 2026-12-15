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
        self.assertEqual((len(self.names), len(offline), len(network)), (794, 790, 4))
        self.assertEqual(lab.inventory_digest(offline),
                         "def4f69ef970ca8935531c30163e0120d8dd2b2e18dae51a1da91a535bd99ec3")
        self.assertEqual(lab.inventory_digest(network),
                         "aa710da161638982b60f298a10d691a882ac7a8c1d19149085ad6f58c9895261")
        previous = [n for n in offline if not n.startswith("test_lab_inventory.")]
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
        log = ("".join("test_case (" + n + ") ... ok\n" for n in names)
               + "Ran 790 tests in 0.1s\nOK\n").encode()
        self.assertEqual(lab.split_result(lab.OFFLINE, log, lab.encode(schedule))["tests"], 790)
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
            tests=790, skip=0, deferred=sorted(lab.LOCAL_TESTS)))])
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
