"""Uji kontrol tanggal tanpa koneksi database."""
import os
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

import date_control as app


class DateControlTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, APP_ENV="development", REPLACE_PARTITION="false",
                                     AS_OF_DATE="2026-12-27", TIMEZONE="Asia/Jakarta"))
        self.enterContext(patch("config.load_dotenv"))
        self.config = self.enterContext(patch.object(app, "read_config", return_value={}))
        self.connect = self.enterContext(patch.object(app.psycopg, "connect"))
        self.connection = self.connect.return_value
        self.cursor = self.connection.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = (True,)
        self.current = self.enterContext(patch("date_control.current_day", return_value=(None, False)))

    def test_ready(self):
        result = app.check_date()
        self.assertEqual(result.status, "READY")
        self.assertEqual(result.as_of_date, date(2026, 12, 27))
        self.config.assert_called_once_with("POSTGRES")
        self.current.assert_called_once_with(self.cursor, result.as_of_date, "Outstanding")
        self.assertFalse(self.connect.call_args.kwargs["autocommit"])
        self.connection.close.assert_called_once()

    def test_skip(self):
        self.current.return_value = (42, True)
        result = app.check_date()
        self.assertEqual(result.status, "SKIP")
        self.assertEqual(result.as_of_date, date(2026, 12, 27))
        self.connection.close.assert_called_once()

    def test_invalid_manual_date(self):
        for value in ("", "2026-02-29", "2026-2-01", "20261227", "2026-W01-2"):
            with self.subTest(value=value):
                os.environ["AS_OF_DATE"] = value
                self.assertEqual(app.check_date().status, "FAILED")
        self.connect.assert_not_called()

    def test_leap_day(self):
        os.environ["AS_OF_DATE"] = "2028-02-29"
        self.assertEqual(app.resolve_date(), date(2028, 2, 29))

    def test_production_midnight_and_year_change(self):
        os.environ.update(APP_ENV="production", AS_OF_DATE="ignored")
        instant = datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc)
        with patch.object(app, "datetime") as clock:
            clock.now.side_effect = lambda zone: instant.astimezone(zone)
            self.assertEqual(app.check_date().as_of_date, date(2026, 12, 31))
            os.environ["TIMEZONE"] = "UTC"
            self.assertEqual(app.resolve_date(), date(2026, 12, 30))

    def test_invalid_zone(self):
        os.environ.update(APP_ENV="production", TIMEZONE="Invalid/Zone")
        self.assertEqual(app.check_date().status, "FAILED")
        self.connect.assert_not_called()

    def test_invalid_mode(self):
        os.environ["APP_ENV"] = "unknown"
        self.assertEqual(app.check_date().status, "FAILED")
        self.connect.assert_not_called()

    def test_connection_failure(self):
        self.connect.side_effect = app.psycopg.OperationalError("dummy-secret")
        with self.assertLogs(level="ERROR") as logs:
            self.assertEqual(app.main(), 1)
        self.assertIn("FAILED", logs.output[0])
        self.assertNotIn("dummy-secret", logs.output[0])

    def test_query_failure(self):
        self.cursor.execute.side_effect = app.psycopg.errors.UndefinedTable("dummy-secret")
        result = app.check_date()
        self.assertEqual(result.status, "FAILED")
        self.assertNotIn("dummy-secret", result.reason)
        self.connection.close.assert_called_once()

    def test_missing_result(self):
        self.cursor.fetchone.return_value = None
        self.assertEqual(app.check_date().status, "FAILED")
        self.connection.close.assert_called_once()
