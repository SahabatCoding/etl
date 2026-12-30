"""Unit test partisi tanpa koneksi database."""
import unittest
from datetime import date
from unittest.mock import MagicMock

from create_table import ValidationError, parent_oid
from partition import check_partition, day_name, ensure_day


class PartitionTests(unittest.TestCase):
    def setUp(self):
        self.cur = MagicMock()
        self.day = date(2026, 12, 31)
        self.parent = (42, "p", "RANGE (as_of_date)")
        self.bounds = "FOR VALUES FROM ('2026-12-31') TO ('2027-01-01')"

    def test_year_boundary(self):
        self.cur.fetchone.side_effect = [self.parent, None, (42, "r", self.bounds)]
        self.assertEqual(ensure_day(self.cur, self.day), "Outstanding_20261231")
        ddl = self.cur.execute.call_args_list[-2].args[0].as_string()
        self.assertIn("2027-01-01", ddl)

    def test_existing(self):
        self.cur.fetchone.side_effect = [self.parent, (43, "r", None), (42, "r", self.bounds)]
        ensure_day(self.cur, self.day)
        self.assertFalse(any("CREATE TABLE" in str(c) for c in self.cur.execute.call_args_list))

    def test_wrong_parent_or_bounds(self):
        for actual in [(50, "r", self.bounds), (42, "r", "DEFAULT"), None]:
            self.cur.fetchone.return_value = actual
            with self.assertRaises(ValidationError):
                check_partition(self.cur, 42, day_name(self.day), self.day)

    def test_wrong_strategy(self):
        for row in [(42, "p", "LIST (as_of_date)"), (42, "r", None)]:
            self.cur.fetchone.return_value = row
            with self.assertRaises(ValidationError):
                parent_oid(self.cur)

    def test_leap_day(self):
        day = date(2028, 2, 29)
        self.cur.fetchone.return_value = (42, "r", "FOR VALUES FROM ('2028-02-29') TO ('2028-03-01')")
        check_partition(self.cur, 42, day_name(day), day)
