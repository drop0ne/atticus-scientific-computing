"""Developer unit checks of binary64 boundaries and R43 resource counters."""

import json
import unittest

from asc import block_conditioning as core


class BlockRoundingTests(unittest.TestCase):
    def test_nearest_even_and_carry(self):
        for n, d, word in (
            (0, 1, "0000000000000000"),
            (2**53 + 1, 2**53, "3ff0000000000000"),
            (2**53 + 3, 2**53, "3ff0000000000002"),
            (-(2**53 + 3), 2**53, "bff0000000000002"),
            (2**54 - 1, 2**53, "4000000000000000"),
            (1, 2**1074, "0000000000000001"),
            (3, 2**1075, "0000000000000002"),
            (-3, 2**1075, "8000000000000002"),
            (2**53 - 1, 2**1075, "0010000000000000"),
            (2**1024 - 2**970 - 1, 1, "7fefffffffffffff"),
        ):
            with self.subTest(expected=word):
                self.assertEqual(core._word(core._Meter(), n, d), word)

    def test_nonzero_loss_and_overflow(self):
        for n, d in ((1, 2**1075), (-1, 2**1075), (1, 2**1076),
                     (2**1024 - 2**970, 1), (-(2**1024), 1)):
            with self.assertRaisesRegex(core.BlockRefusal, "^UNREPRESENTABLE$"):
                core._word(core._Meter(), n, d)

    def test_grid_and_signed_zero_covariance(self):
        meter = core._Meter()
        self.assertEqual(core._integer(meter, "8000000000000001"), -1)
        self.assertEqual(core._integer(meter, "7fefffffffffffff"), (2**53 - 1) << 2045)
        one, three = "3ff0000000000000", "4008000000000000"
        negative, positive = "8000000000000000", "0000000000000000"
        self.assertEqual(core._integer(meter, negative), 0)
        matrix = [[one, negative], [positive, one]]
        self.assertEqual(core._stored_covariance(meter, matrix, 3),
                         [[three, negative], [positive, three]])
        self.assertIsNone(core._stored_covariance(meter, matrix, 2))


class BlockBudgetTests(unittest.TestCase):
    def test_integer_limit_and_hex_reduction(self):
        meter = core._Meter()
        meter((1 << 65_536) - 1)
        self.assertEqual(meter.max_bits, 65_536)
        with self.assertRaisesRegex(core.BlockRefusal, "^RESOURCE$"):
            meter(-(1 << 65_536))
        large = (1 << 20_000) + 1
        self.assertEqual(core._pair(core._Meter(), -3 * large, 6),
                         [hex(-large), "0x2"])

    def test_work_limit(self):
        meter = core._Meter()
        for _ in range(16_384 - meter.work):
            meter(0)
        self.assertEqual(meter.work, 16_384)
        with self.assertRaisesRegex(core.BlockRefusal, "^RESOURCE$"):
            meter(0)

    def test_diagnostic_limit(self):
        meter = core._Meter()
        empty = json.dumps(meter.finish(data=""), separators=(",", ":"))
        padding = "x" * (262_144 - len(empty))
        self.assertEqual(meter.finish(data=padding)["data"], padding)
        with self.assertRaisesRegex(core.BlockRefusal, "^RESOURCE$"):
            meter.finish(data=padding + "x")
