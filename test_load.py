"""Unit test COPY tanpa database."""
import unittest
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
        self.rows = [(None,) * 79] * 3

    def check_cleanup(self):
        self.conn.commit.assert_not_called()
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()
        self.conn.cursor.return_value.__exit__.assert_called_once()

    def test_copy(self):
        with self.assertLogs(level="INFO") as logs:
            total = load.copy_batches(mapping.EXPECTED, [self.rows[:2], self.rows[2:]])
        self.assertEqual(total, 3)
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
        self.assertEqual(load.copy_batches(mapping.EXPECTED, []), 0)
        self.cursor.copy.assert_not_called()
        self.check_cleanup()

    def test_failed_copy(self):
        self.stream.write_row.side_effect = [None, RuntimeError("error")]
        with self.assertRaises(RuntimeError):
            load.copy_batches(mapping.EXPECTED, [self.rows])
        self.check_cleanup()

    def test_cancel(self):
        self.stream.write_row.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            load.copy_batches(mapping.EXPECTED, [self.rows])
        self.check_cleanup()
