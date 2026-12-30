"""Tes fingerprint tanpa akses database."""
import unittest
from datetime import date
from decimal import Decimal

from checkpoint import fingerprint_row, valid_stage


class CheckpointTests(unittest.TestCase):
    def test_fingerprint(self):
        self.assertEqual(fingerprint_row([1, Decimal("2.00")]), fingerprint_row([1, 2]))
        self.assertNotEqual(fingerprint_row([1, "A"]), fingerprint_row([1, "B"]))
        self.assertNotEqual(fingerprint_row([None]), fingerprint_row([""]))

    def test_stage_name(self):
        day = date(2026, 12, 27)
        self.assertTrue(valid_stage("stg_Outstanding_20261227_0123456789abcdef", day, "Outstanding"))
        self.assertFalse(valid_stage("Outstanding", day, "Outstanding"))
