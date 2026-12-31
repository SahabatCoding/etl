"""Unit test COPY tanpa database."""
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

import load
import mapping


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock(autocommit=False)
        self.columns = [(n,) for n in mapping.EXPECTED]
        self.enterContext(patch("load.create_staging", return_value="stg_test"))
        self.publish = self.enterContext(patch("load.publish", return_value=None))
        self.cursor = self.conn.cursor.return_value.__enter__.return_value
        self.stream = self.cursor.copy.return_value.__enter__.return_value
        self.position = date(2026, 12, 27)
        self.rows = [(None,) * 78 + (self.position,)] * 3
        self.cursor.fetchone.return_value = (3, None, None, None, 0, 3, 3)

    def check_cleanup(self):
        self.conn.commit.assert_not_called()
        self.conn.rollback.assert_called_once()
        self.conn.cursor.return_value.__exit__.assert_called_once()

    def test_copy(self):
        with self.assertLogs(level="INFO") as logs:
            report = load.copy_batches(self.conn, self.columns, [self.rows[:2], self.rows[2:]], self.position)
        self.assertTrue(report.passed)
        self.assertEqual(report.source, 3)
        self.assertEqual(report.batch_count, 2)
        self.cursor.execute.assert_called_once()
        self.assertEqual(self.cursor.execute.call_args.args[1], (self.position,))
        self.assertIn("Batch 002 | Baris 1 | Total sementara 3", str(logs.output))
        self.assertIn("ROLLED BACK", str(logs.output))
        self.publish.assert_called_once()
        names = ", ".join(f'"{n}"' for n in mapping.EXPECTED)
        self.assertEqual(self.cursor.copy.call_args.args[0].as_string(),
                         f'COPY "bronze_promas"."stg_test" ({names}) FROM STDIN')
        self.assertEqual(self.stream.write_row.call_count, 3)
        self.check_cleanup()

    def test_empty(self):
        self.cursor.fetchone.return_value = (0, None, None, None, 0, 0, 0)
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(self.conn, self.columns, [], self.position)
        self.assertFalse(report.passed)
        self.cursor.copy.assert_not_called()
        self.check_cleanup()

    def test_failed_copy(self):
        self.stream.write_row.side_effect = [None, RuntimeError("error")]
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.assertFalse(report.passed)
        self.check_cleanup()

    def test_cancel(self):
        self.stream.write_row.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.check_cleanup()

    def test_commit_once_after_count(self):
        def confirm():
            self.cursor.fetchone.assert_called_once()
            self.assertEqual(self.stream.write_row.call_count, 3)
        self.conn.commit.side_effect = confirm
        report = load.copy_batches(self.conn, self.columns, [self.rows[:2], self.rows[2:]],
                                   self.position, dry_run=False)
        self.assertEqual(report.transaction, "COMMITTED")
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()

    def test_count_mismatch_in_commit_mode(self):
        self.cursor.fetchone.return_value = (2, None, None, None, 0, 2, 2)
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.assertFalse(report.passed)
        self.check_cleanup()

    def test_lost_commit_response(self):
        self.conn.commit.side_effect = load.psycopg.OperationalError("secret")
        with self.assertRaises(load.CommitUnknown), self.assertLogs(level="INFO") as logs:
            load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()
        for value in ("COMMITTED", "ROLLED BACK", "secret"):
            self.assertNotIn(value, str(logs.output))

    def test_rollback_failure(self):
        self.conn.rollback.side_effect = load.psycopg.OperationalError("secret")
        with self.assertRaises(load.psycopg.Error), self.assertLogs(level="INFO") as logs:
            load.copy_batches(self.conn, self.columns, [self.rows], self.position)
        self.assertNotIn("ROLLED BACK", str(logs.output))

    def test_stream_failure_in_commit_mode(self):
        def source():
            yield self.rows
            raise RuntimeError("secret")
        with self.assertLogs(level="ERROR"):
            report = load.copy_batches(self.conn, self.columns, source(), self.position, dry_run=False)
        self.assertFalse(report.passed)
        self.check_cleanup()

    def test_interrupted_after_validation(self):
        with patch.object(load.Validation, "log", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.check_cleanup()

    def test_server_rejected_commit(self):
        self.conn.commit.side_effect = load.psycopg.errors.SerializationFailure("rejected")
        with self.assertRaises(load.Retryable):
            load.copy_batches(self.conn, self.columns, [self.rows], self.position, dry_run=False)
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_called_once()
