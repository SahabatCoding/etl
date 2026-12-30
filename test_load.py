"""Unit test COPY tanpa database."""
import unittest
from datetime import date
from unittest.mock import patch

import load
import mapping


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("load.read_config", return_value={"autocommit": True}))
        self.connect = self.enterContext(patch("load.psycopg.connect"))
        self.conn = self.connect.return_value
        self.cursor = self.conn.cursor.return_value.__enter__.return_value
        self.stream = self.cursor.copy.return_value.__enter__.return_value
        self.position = date(2026, 12, 27)
        self.rows = [(None,) * 78 + (self.position,)] * 3
        self.cursor.fetchone.return_value = (3,)

    def check_cleanup(self):
        self.conn.commit.assert_not_called()
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()
        self.conn.cursor.return_value.__exit__.assert_called_once()

    def test_copy(self):
        with self.assertLogs(level="INFO") as logs:
            report = load.copy_batches(mapping.EXPECTED, [self.rows[:2], self.rows[2:]], self.position)
        self.assertTrue(report.passed)
        self.assertEqual(report.source, 3)
        self.assertEqual(report.batch_count, 2)
        self.cursor.execute.assert_called_once()
        self.assertEqual(self.cursor.execute.call_args.args[1], (self.position,))
        self.assertIn("Batch 002 | Baris 1 | Total sementara 3", str(logs.output))
        self.assertIn("ROLLBACK", str(logs.output))
        self.connect.assert_called_once_with(autocommit=False)
        names = ", ".join(f'"{n}"' for n in mapping.EXPECTED)
        self.assertEqual(self.cursor.copy.call_args.args[0].as_string(),
                         f'COPY bronze_promas."Outstanding" ({names}) FROM STDIN'.replace(
                             "bronze_promas", '"bronze_promas"'))
        self.assertEqual(self.stream.write_row.call_count, 3)
        self.check_cleanup()

    def test_empty(self):
        self.cursor.fetchone.return_value = (0,)
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(mapping.EXPECTED, [], self.position)
        self.assertFalse(report.passed)
        self.cursor.copy.assert_not_called()
        self.check_cleanup()

    def test_failed_copy(self):
        self.stream.write_row.side_effect = [None, RuntimeError("error")]
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(mapping.EXPECTED, [self.rows], self.position)
        self.assertFalse(report.passed)
        self.check_cleanup()

    def test_cancel(self):
        self.stream.write_row.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            load.copy_batches(mapping.EXPECTED, [self.rows], self.position)
        self.check_cleanup()
