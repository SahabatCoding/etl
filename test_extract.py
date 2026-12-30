"""Simulasi alur utama tanpa koneksi produksi."""
import os
import unittest
from datetime import date
from unittest.mock import patch

import config
import extract
import main
import mapping
from date_control import DateCheck
from validate import Validation


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.position = date(2026, 12, 27)
        self.check = self.enterContext(patch("main.check_date"))
        self.check.return_value = DateCheck("READY", self.position, "test")
        self.enterContext(patch("config.load_environment"))
        self.enterContext(patch.dict(os.environ, BATCH_SIZE="50000", MYSQL_READ_TIMEOUT="3600"))
        self.enterContext(patch("main.load_columns", return_value=[(n,) for n in mapping.EXPECTED]))
        self.enterContext(patch("extract.read_config", return_value={}))
        self.connect = self.enterContext(patch("extract.pymysql.connect"))
        self.cursor = self.connect.return_value.cursor.return_value.__enter__.return_value
        self.cursor.description = [(name,) for name in mapping.EXPECTED]
        self.copy = self.enterContext(patch("main.copy_batches"))

    def test_skip_and_failure(self):
        for status, code in [("SKIP", 0), ("FAILED", 1)]:
            self.check.return_value = DateCheck(status, self.position, "test")
            self.assertEqual(main.main(), code)
        self.connect.assert_not_called()
        self.copy.assert_not_called()

    def test_one_select_three_batches(self):
        lengths = []

        def consume(names, batches, position):
            self.assertEqual(position, self.position)
            self.assertEqual(names, mapping.EXPECTED)
            lengths.extend(map(len, batches))
            return Validation(position, batch_count=3, source=sum(lengths),
                              destination=sum(lengths), duplicate=False, complete=True)

        self.copy.side_effect = consume
        self.cursor.fetchmany.side_effect = [[()] * 50000, [()] * 50000, [()], []]
        with self.assertLogs(level="INFO") as logs:
            self.assertEqual(main.main(), 0)
        self.assertIn("ROLLBACK", str(logs.output))
        self.assertEqual(lengths, [50000, 50000, 1])
        self.assertEqual(self.connect.call_args.kwargs["read_timeout"], 3600)
        self.assertIs(self.connect.call_args.kwargs["cursorclass"], extract.pymysql.cursors.SSCursor)
        setup, query = self.cursor.execute.call_args_list
        self.assertEqual(setup.args, ("SET @tanggalNext := %s", (self.position,)))
        self.assertTrue(query.args[0].strip().startswith("SELECT"))
        self.assertIn("CAST(@tanggalNext AS DATE) AS as_of_date", query.args[0])
        self.cursor.fetchmany.assert_called_with(50000)
        self.connect.return_value.close.assert_called_once()

    def test_validation_failure_stops_main(self):
        self.copy.return_value = Validation(self.position, error="Sumber kosong")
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
