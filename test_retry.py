"""Pengujian retry tanpa koneksi database dan tanpa jeda sungguhan."""
import os
import unittest
from datetime import date
from unittest.mock import MagicMock, Mock, call, patch

import psycopg
import pymysql

import config
import main
from retry import Retryable, run_with_retry, transient_reason


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.monitor = self.enterContext(patch("monitoring.Monitor")).return_value
        self.enterContext(patch.dict(os.environ, clear=True, BATCH_SIZE="50000",
                                     MYSQL_READ_TIMEOUT="3600"))
        self.enterContext(patch("config.load_environment"))
        self.wait = self.enterContext(patch("retry.sleep"))
        self.day = date(2026, 12, 27)
        self.resolve = self.enterContext(patch("main.resolve_date", return_value=self.day))
        self.enterContext(patch("date_control.read_config", return_value={}))
        self.connect = self.enterContext(patch("date_control.psycopg.connect"))
        self.status = self.enterContext(patch("date_control.current_day", return_value=(None, False)))
        self.enterContext(patch("main.load_columns", return_value=[("as_of_date",)]))
        self.source = self.enterContext(patch("main.open_source"))

    def db(self):
        conn = MagicMock(autocommit=False)
        conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (True,)
        return conn

    def test_config(self):
        self.assertEqual(config.read_retry_config(), (3, 30))
        for key, value in [("RETRY_ENABLED", "yes"), ("MAX_RETRIES", "-1"),
                           ("MAX_RETRIES", "1000"), ("RETRY_DELAY", "0"),
                           ("RETRY_DELAY", "1.5")]:
            with patch.dict(os.environ, {key: value}), self.assertRaises(config.ConfigError):
                config.read_retry_config()

    def test_recovery(self):
        operation = Mock(side_effect=[Retryable(), Retryable(), "ok"])
        with self.assertLogs(level="WARNING"):
            self.assertEqual(run_with_retry(self.day, operation, 3, 5), "ok")
        self.assertEqual(self.wait.call_args_list, [call(5), call(10)])

    def test_exhausted_before_transaction(self):
        self.connect.side_effect = psycopg.errors.ConnectionTimeout("secret")
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 1)
        self.assertEqual(self.connect.call_count, 4)
        self.assertEqual(self.monitor.start_attempt.call_args_list, [call(i) for i in range(4)])
        self.assertEqual(self.monitor.update.call_args.kwargs["status"], "FAILED")
        self.assertIn("Batas retry", self.monitor.update.call_args.kwargs["message"])
        self.assertNotIn("secret", self.monitor.update.call_args.kwargs["message"])
        self.assertEqual(self.wait.call_args_list, [call(30), call(60), call(120)])
        self.assertNotIn("secret", str(logs.output))
        self.source.assert_not_called()

    def test_connect_timeout_then_skip_in_same_run(self):
        self.connect.side_effect = [psycopg.errors.ConnectionTimeout(), self.db()]
        self.status.return_value = (42, True)
        with self.assertLogs(level="WARNING"):
            self.assertEqual(main.main(), 0)
        self.assertEqual(self.connect.call_count, 2)
        self.wait.assert_called_once_with(30)
        self.assertEqual(self.monitor.start_attempt.call_args_list, [call(0), call(1)])
        self.monitor.update.assert_called_once_with(status="SKIP", message=None)
        self.source.assert_not_called()

    def test_disabled_or_zero(self):
        self.connect.side_effect = TimeoutError()
        for settings in [{"RETRY_ENABLED": "false"}, {"MAX_RETRIES": "0"}]:
            with patch.dict(os.environ, settings), self.assertLogs(level="ERROR"):
                self.assertEqual(main.main(), 1)
            self.connect.assert_called_once()
            self.connect.reset_mock()
        self.wait.assert_not_called()

    def test_recheck_before_mysql(self):
        first, second = self.db(), self.db()
        self.connect.side_effect = [first, second]
        self.status.side_effect = [(None, False), (42, True)]
        self.source.side_effect = pymysql.OperationalError(2013, "secret")

        def pause(seconds):
            first.rollback.assert_called_once()
            first.close.assert_called_once()
            self.connect.assert_called_once()

        self.wait.side_effect = pause
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 0)
        self.resolve.assert_called_once()
        self.wait.assert_called_once_with(30)
        self.assertEqual([c.args[1] for c in self.status.call_args_list], [self.day] * 2)
        self.source.assert_called_once()
        second.close.assert_called_once()
        self.assertIn("SKIP", str(logs.output))
        self.assertNotIn("secret", str(logs.output))

    def test_rollback_unconfirmed(self):
        conn = self.connect.return_value = self.db()
        conn.rollback.side_effect = TimeoutError()
        self.source.side_effect = pymysql.OperationalError(2013, "secret")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(main.main(), 1)
        conn.rollback.assert_called_once()
        self.wait.assert_not_called()

    def test_stream_timeout_with_unconfirmed_rollback_stops(self):
        conn = self.connect.return_value = self.db()
        conn.rollback.side_effect = ConnectionResetError()
        self.source.return_value.__enter__.return_value.fetchmany.side_effect = TimeoutError()
        columns = [(name,) for name in ("as_of_date", "pokokAwal", "saldoPokok", "saldoBunga")]
        with patch("main.load_columns", return_value=columns), \
                patch("load.create_staging", return_value="stg_test"), self.assertLogs(level="ERROR") as logs:
            self.assertEqual(main.main(), 1)
        self.assertIn("Rollback tidak terkonfirmasi", str(logs.output))
        conn.rollback.assert_called_once()
        conn.commit.assert_not_called()
        self.connect.assert_called_once()
        self.wait.assert_not_called()

    def test_terminal_errors(self):
        self.connect.return_value = self.db()
        for error, code in [(pymysql.OperationalError(1045, "secret"), 1),
                            (psycopg.errors.InvalidPassword(), 1),
                            (main.ColumnMismatch(), 1), (main.ValidationError(), 1),
                            (RuntimeError("secret"), 1), (KeyboardInterrupt(), 130)]:
            self.source.side_effect = error
            with self.assertLogs(level="WARNING") as logs:
                self.assertEqual(main.main(), code)
            self.assertNotIn("secret", str(logs.output))
        self.wait.assert_not_called()

    def test_validation_failure_recorded_without_retry(self):
        with patch("main.run_once", side_effect=main.ValidationError("SUM saldoPokok berbeda")) as run, \
                patch("monitoring.Monitor") as monitor, self.assertLogs(level="ERROR"):
            self.assertEqual(main.main(), 1)
        run.assert_called_once()
        self.wait.assert_not_called()
        monitor.return_value.update.assert_called_once_with(status="FAILED", message="SUM saldoPokok berbeda")

    def test_unknown_commit(self):
        self.connect.return_value = self.db()
        self.source.return_value.__exit__.side_effect = ConnectionResetError()
        with patch("main.copy_batches", side_effect=main.CommitUnknown), self.assertLogs() as logs:
            self.assertEqual(main.main(), 2)
        self.assertIn("Periksa data", str(logs.output))
        self.monitor.update.assert_called_once_with(status="UNKNOWN", message="Periksa data tujuan sebelum mengulang.")
        self.connect.assert_called_once()
        self.wait.assert_not_called()

    def test_stream_cleanup_does_not_mask_retry(self):
        self.connect.side_effect = [self.db(), self.db()]
        self.status.side_effect = [(None, False), (42, True)]
        self.source.return_value.__exit__.side_effect = ConnectionResetError()
        with patch("main.copy_batches", side_effect=Retryable()), self.assertLogs():
            self.assertEqual(main.main(), 0)
        self.wait.assert_called_once_with(30)

    def test_interrupt_during_wait(self):
        self.connect.side_effect = TimeoutError()
        self.wait.side_effect = KeyboardInterrupt
        with self.assertLogs(level="WARNING"):
            self.assertEqual(main.main(), 130)
        self.connect.assert_called_once()

    def test_recognized_failures_only(self):
        for code in (1205, 1213, 2006, 2013):
            self.assertTrue(transient_reason(pymysql.OperationalError(code, "secret")))
        self.assertTrue(transient_reason(psycopg.errors.DeadlockDetected()))
        self.assertIsNone(transient_reason(psycopg.errors.UniqueViolation()))
        self.assertIsNone(transient_reason(psycopg.OperationalError("timeout")))
