"""Validasi dengan batch sintetis tanpa koneksi database."""
import unittest
from datetime import date
from decimal import Decimal

from validate import Validation
from unittest.mock import MagicMock, patch

import psycopg

from load import copy_batches


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.position = date(2026, 12, 27)
        self.names = ["as_of_date", "idGadai", "pokokAwal", "saldoPokok", "saldoBunga"]
        self.rows = [(self.position, i, None, None, None) for i in (1, 2)]
        self.conn = MagicMock(autocommit=False)
        self.enterContext(patch("load.create_staging", return_value="stg_test"))
        self.enterContext(patch("load.publish", return_value=None))
        self.cursor = self.conn.cursor.return_value.__enter__.return_value

    def run_copy(self, batches, count):
        self.cursor.fetchone.return_value = (count, None, None, None, 0, count, count)
        with self.assertLogs(level="INFO") as logs:
            result = copy_batches(self.conn, [(n,) for n in self.names], batches, self.position)
        self.logs = " ".join(logs.output)
        self.assertIn("PASSED" if result.passed else "FAILED", self.logs)
        self.conn.rollback.assert_called_once()
        self.conn.commit.assert_not_called()
        return result

    def test_count_before_rollback(self):
        def check_query(query, params):
            self.conn.rollback.assert_not_called()
            query = query.as_string()
            self.assertIn("COUNT(*)", query)
            self.assertIn("WHERE as_of_date IS DISTINCT FROM %s", query)
            self.assertEqual(params, (self.position,))
        self.cursor.execute.side_effect = check_query
        result = self.run_copy([self.rows], 2)
        self.assertTrue(result.passed)
        self.assertEqual(result.difference, 0)
        self.assertFalse(result.duplicate)

    def test_zero_equals_zero_still_fails(self):
        result = self.run_copy([], 0)
        self.assertFalse(result.passed)
        self.assertIn("kosong", result.error)
        self.assertEqual(result.difference, 0)

    def test_too_few_rows(self):
        result = self.run_copy([self.rows], 1)
        self.assertFalse(result.passed)
        self.assertEqual(result.difference, 1)

    def test_too_many_rows(self):
        result = self.run_copy([self.rows], 3)
        self.assertFalse(result.passed)
        self.assertEqual(result.difference, -1)

    def test_bad_dates_stop_before_next_copy(self):
        bad = [(None, 3), (date(2026, 12, 28), 4)]
        result = self.run_copy([self.rows, bad, self.rows], 0)
        self.assertFalse(result.passed)
        self.assertEqual(result.wrong_dates, 2)
        self.assertEqual(result.source, 4)
        self.assertIn("Tujuan N/A", self.logs)
        self.assertIn("Duplikasi N/A", self.logs)
        self.cursor.copy.assert_called_once()
        self.cursor.execute.assert_not_called()

    def test_duplicate_does_not_leak_details(self):
        self.cursor.copy.return_value.__exit__.side_effect = [
            False, psycopg.errors.UniqueViolation("secret-row")]
        result = self.run_copy([self.rows, self.rows], 0)
        self.assertFalse(result.passed)
        self.assertTrue(result.duplicate)
        self.assertEqual(result.batch_count, 2)
        self.cursor.execute.assert_not_called()
        self.assertNotIn("secret-row", self.logs)
        self.assertIn("Selisih N/A", self.logs)

    def test_count_error(self):
        self.cursor.execute.side_effect = psycopg.OperationalError("secret-row")
        result = self.run_copy([self.rows], 2)
        self.assertFalse(result.passed)
        self.assertIsNone(result.destination)
        self.assertIn("COUNT", self.logs)
        self.assertNotIn("secret-row", self.logs)

    def test_invalid_count(self):
        result = self.run_copy([self.rows], None)
        self.assertFalse(result.passed)
        self.assertIsNone(result.difference)

    def test_stream_failure(self):
        def interrupted():
            yield self.rows
            raise RuntimeError("secret-row")
        result = self.run_copy(interrupted(), 2)
        self.assertFalse(result.passed)
        self.assertIn("N/A (2 terbaca)", self.logs)
        self.assertNotIn("secret-row", self.logs)
        self.cursor.execute.assert_not_called()

    def test_aggregate_validation(self):
        source = (2, Decimal("0.00"), Decimal("0.10"), None)
        good = (*source, 0, 2, 2)
        for i, value, message in [
                (0, 3, "Jumlah"), (1, None, "pokokAwal"),
                (1, Decimal("1"), "pokokAwal"), (2, Decimal("0.11"), "saldoPokok"),
                (3, Decimal("0"), "saldoBunga"), (4, 1, "Tanggal"),
                (5, 1, "kosong"), (6, 1, "Duplikasi")]:
            with self.subTest(i=i, value=value):
                report = Validation(self.position, source=2)
                row = list(good)
                row[i] = value
                report.compare(source, row)
                self.assertFalse(report.passed)
                self.assertIn(message, report.error)
        for left, right in [(None, good), (source, None), (source, good[:4]),
                            ((None, None, None, None), good)]:
            report = Validation(self.position, source=2)
            report.compare(left, right)
            self.assertFalse(report.passed)
            self.assertIn("tidak tersedia", report.error)
        report = Validation(self.position, source=2)
        report.compare(source, good)
        self.assertTrue(report.passed)
