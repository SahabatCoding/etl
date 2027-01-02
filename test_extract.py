"""Simulasi alur utama tanpa koneksi produksi."""
import os
import unittest
from datetime import date
from unittest.mock import MagicMock, Mock, patch

import config
import extract
import load
import main
import mapping
from date_control import DateCheck
from validate import Validation


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("monitoring.Monitor"))
        self.position = date(2026, 12, 27)
        self.lock = self.enterContext(patch("main.locked_date"))
        self.check = self.lock.return_value.__enter__
        self.enterContext(patch("main.resolve_date", return_value=self.position))
        self.check.return_value = (None, DateCheck("READY", self.position, "test"))
        self.enterContext(patch("config.load_environment"))
        self.enterContext(patch.dict(os.environ, REPLACE_PARTITION="false", DRY_RUN="true", BATCH_SIZE="50000", MYSQL_READ_TIMEOUT="3600"))
        self.enterContext(patch("main.load_columns", return_value=[(n,) for n in mapping.EXPECTED]))
        self.enterContext(patch("extract.read_config", return_value={}))
        self.connect = self.enterContext(patch("extract.pymysql.connect"))
        self.cursor = self.connect.return_value.cursor.return_value
        self.cursor.description = [(name,) for name in mapping.EXPECTED]
        self.copy = self.enterContext(patch("main.copy_batches"))

    def test_skip_and_failure(self):
        for status, code in [("SKIP", 0), ("FAILED", 1)]:
            self.check.return_value = (None, DateCheck(status, self.position, "test"))
            self.assertEqual(main.main(), code)
        self.connect.assert_not_called()
        self.copy.assert_not_called()

    def test_one_select_three_batches(self):
        lengths = []

        def consume(connection, columns, batches, position, *, dry_run, replace):
            self.assertFalse(replace)
            names = [c[0] for c in columns]
            self.assertTrue(dry_run)
            self.assertEqual(position, self.position)
            self.assertEqual(names, mapping.EXPECTED)
            lengths.extend(map(len, batches))
            return Validation(position, batch_count=3, source=sum(lengths),
                              destination=sum(lengths), duplicate=False, complete=True, transaction="ROLLED BACK")

        self.copy.side_effect = consume
        self.cursor.fetchmany.side_effect = [[()] * 50000, [()] * 50000, [()], []]
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 0)
        self.assertIn("ROLLED BACK", str(logs.output))
        self.assertEqual(lengths, [50000, 50000, 1])
        self.assertEqual(self.connect.call_args.kwargs["read_timeout"], 3600)
        self.assertIs(self.connect.call_args.kwargs["cursorclass"], extract.pymysql.cursors.SSCursor)
        session, setup, query = self.cursor.execute.call_args_list
        self.assertIn("SET SESSION net_write_timeout", session.args[0])
        self.assertEqual(session.args[1], (3600,))
        self.assertEqual(setup.args, ("SET @tanggalNext := %s", (self.position,)))
        self.assertTrue(query.args[0].strip().startswith("SELECT"))
        self.assertIn("CAST(@tanggalNext AS DATE) AS as_of_date", query.args[0])
        self.cursor.fetchmany.assert_called_with(50000)
        self.connect.return_value.close.assert_called_once()

    def test_validation_failure_stops_main(self):
        self.copy.return_value = Validation(self.position, error="Sumber kosong", transaction="ROLLED BACK")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(main.main(), 1)
        self.connect.return_value.close.assert_called_once()

    def test_empty_and_exact_batch(self):
        self.cursor.fetchmany.side_effect = [[], [1, 2], []]
        self.assertEqual(list(extract.batches(self.cursor, 2)), [])
        self.assertEqual(list(extract.batches(self.cursor, 2)), [[1, 2]])

    def test_column_mismatch(self):
        fields = self.cursor.description
        for bad in [fields[::-1], fields[1:], [("Produk",)] + fields[1:]]:
            self.cursor.description = bad
            with self.assertLogs(level="ERROR"):
                self.assertEqual(main.main(), 1)
        self.copy.assert_not_called()
        self.assertEqual(self.connect.return_value.close.call_count, 3)

    def test_invalid_config(self):
        for key in ("BATCH_SIZE", "MYSQL_READ_TIMEOUT"):
            for value in ("0", "-5", "1.5", "", "x"):
                with patch.dict(os.environ, {key: value}), self.assertRaises(config.ConfigError):
                    config.read_batch_config()

    def test_read_failure_is_redacted(self):
        self.cursor.execute.side_effect = RuntimeError("dummy-secret")
        with self.assertLogs(level="ERROR") as logs:
            self.assertEqual(main.main(), 1)
        self.assertNotIn("dummy-secret", str(logs.output))
        self.connect.return_value.close.assert_called_once()

    def test_default_dry_run(self):
        del os.environ["DRY_RUN"]
        self.assertTrue(config.read_dry_run())

    def test_invalid_mode(self):
        for value in ("1", "yes", "", "falsee"):
            with patch.dict(os.environ, DRY_RUN=value), self.assertLogs(level="ERROR"):
                self.assertEqual(main.main(), 1)
        self.connect.assert_not_called()
        self.check.assert_not_called()

    def test_success_after_commit(self):
        os.environ["DRY_RUN"] = "false"
        self.copy.return_value = Validation(self.position, source=2, destination=2, duplicate=False,
                                            complete=True, transaction="COMMITTED")
        self.connect.return_value.close.side_effect = ConnectionResetError()
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 0)
        self.lock.assert_called_once_with(self.position, False, session=False)
        self.assertEqual(self.copy.call_args.kwargs, {"dry_run": False, "replace": False})
        self.copy.assert_called_once()
        self.assertIn("penutupan sumber gagal", str(logs.output))
        self.assertIn("SUCCESS", str(logs.output))

    def test_disconnected_stream_is_discarded_and_retried(self):
        postgres = MagicMock(autocommit=False)
        self.check.return_value = (postgres, DateCheck("READY", self.position, "test"))
        self.enterContext(patch.dict(os.environ, DRY_RUN="false", RETRY_ENABLED="true",
                                     MAX_RETRIES="1", RETRY_DELAY="1"))
        self.enterContext(patch("retry.sleep"))
        mysql = extract.pymysql.connections.Connection(defer_connect=True)
        mysql._current_timeout = mysql._read_timeout
        mysql._sock = Mock()
        mysql._rfile = Mock()
        mysql._rfile.read.return_value = b""
        cursor = mysql.cursor(extract.pymysql.cursors.SSCursor)
        cursor._executed = "SELECT"
        cursor.description = self.cursor.description
        result = extract.pymysql.connections.MySQLResult(mysql)
        result.unbuffered_active = True
        mysql._result = cursor._result = result
        self.enterContext(patch.object(mysql, "cursor", return_value=cursor))
        self.enterContext(patch.object(cursor, "execute"))
        self.connect.side_effect = [mysql, self.connect.return_value]
        values = {"as_of_date": self.position, "tanggalCair": self.position, "idGadai": 1}
        self.cursor.fetchmany.side_effect = [[tuple(values.get(name) for name in mapping.EXPECTED)], []]
        self.copy.side_effect = load.copy_batches
        self.enterContext(patch("load.create_staging", return_value="stg_test"))
        self.enterContext(patch("load.publish", return_value=None))
        postgres.cursor.return_value.__enter__.return_value.fetchone.return_value = (
            1, None, None, None, 0, 1, 1
        )
        with self.assertLogs(level="INFO") as logs:
            status = main.main()
        self.assertEqual(status, 0, logs.output)
        self.assertIn("MySQL 2013", str(logs.output))
        self.assertIn("SUCCESS", str(logs.output))
        self.assertEqual(self.copy.call_count, 2)
        postgres.commit.assert_called_once()
        postgres.rollback.assert_called_once()
        self.assertFalse(result.unbuffered_active)
        self.assertIsNone(result.connection)
        self.assertIsNone(cursor.connection)
        self.assertFalse(mysql.open)

    def test_unknown_no_retry(self):
        os.environ["DRY_RUN"] = "false"
        self.copy.side_effect = main.CommitUnknown()
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 2)
        self.copy.assert_called_once()
        self.connect.return_value.close.assert_called_once()
        self.assertIn("UNKNOWN", str(logs.output))
        self.assertNotIn("SUCCESS", str(logs.output))

    def test_limit_requires_dry_run(self):
        for mode, cap in [("false", 1000), ("true", 0), ("true", -1)]:
            with patch.dict(os.environ, DRY_RUN=mode), self.assertLogs(level="ERROR"):
                self.assertEqual(main.main(cap), 1)
        self.connect.assert_not_called()
        self.check.assert_not_called()

    def test_limit_applies_to_outer_select_only(self):
        self.copy.return_value = Validation(self.position, source=1, destination=1, complete=True,
                                            duplicate=False, transaction="ROLLED BACK")
        self.assertEqual(main.main(1000), 0)
        session, setup, query = self.cursor.execute.call_args_list
        self.assertIn("SET SESSION net_write_timeout", session.args[0])
        self.assertEqual(session.args[1], (3600,))
        self.assertTrue(query.args[0].endswith("GROUP BY trans_payctrl.idGadai\nLIMIT 1000"))
        self.assertTrue(self.copy.call_args.kwargs["dry_run"])

    def test_replace_enabled(self):
        os.environ["REPLACE_PARTITION"] = "true"
        self.check.return_value = (None, DateCheck("REPLACE", self.position, "test"))
        self.copy.return_value = Validation(self.position, source=1, destination=1, complete=True,
                                            duplicate=False, transaction="ROLLED BACK")
        self.assertEqual(main.main(), 0)
        self.lock.assert_called_once_with(self.position, True, session=False)
        self.assertTrue(self.copy.call_args.kwargs["replace"])

    def test_bad_replace_stops_before_mysql(self):
        os.environ["REPLACE_PARTITION"] = "yes"
        with self.assertLogs(level="ERROR"):
            self.assertEqual(main.main(), 1)
        self.lock.assert_not_called()
        self.connect.assert_not_called()
