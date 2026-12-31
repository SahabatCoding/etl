"""Simulasi aturan staging dan batas transaksi."""
import os
import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from config import ConfigError, read_replace
from date_control import decide, locked_date
from load import copy_batches
from partition import publish, ValidationError


class StagingTests(unittest.TestCase):
    day = date(2026, 12, 27)

    def test_config(self):
        with patch("config.load_environment"), patch.dict(os.environ, clear=True):
            self.assertFalse(read_replace())
            os.environ["REPLACE_PARTITION"] = "true"
            self.assertTrue(read_replace())
            for value in ("yes", "1", "TRUE", ""):
                os.environ["REPLACE_PARTITION"] = value
                with self.assertRaises(ConfigError):
                    read_replace()

    def test_decisions(self):
        for filled, replace, status in [(False, False, "READY"), (False, True, "READY"),
                                        (True, False, "SKIP"), (True, True, "REPLACE")]:
            self.assertEqual(decide(self.day, filled, replace).status, status)

    def test_lock_conflict(self):
        with patch("date_control.read_config", return_value={}), patch("date_control.psycopg.connect") as connect:
            db = connect.return_value
            db.cursor.return_value.__enter__.return_value.fetchone.return_value = (False,)
            with patch("date_control.current_day") as check, locked_date(self.day, True) as (_, status):
                self.assertEqual(status.status, "FAILED")
                check.assert_not_called()
                db.close.assert_not_called()
            db.close.assert_called_once()

    def test_race_does_not_overwrite(self):
        with patch("partition.relation", return_value=(42,)), patch("partition.current_day", return_value=(42, True)):
            with self.assertRaises(ValidationError):
                publish(MagicMock(), "stage", self.day, 1, replace=False)

    def test_bad_date_never_attaches(self):
        conn = MagicMock(autocommit=False)
        with patch("load.create_staging", return_value="stg_test"), patch("load.publish") as attach:
            with self.assertLogs(level="ERROR"):
                report = copy_batches(conn, [(n,) for n in ("as_of_date", "pokokAwal", "saldoPokok", "saldoBunga")],
                                      [[(None, None, None, None)]], self.day, dry_run=False)
            self.assertFalse(report.passed)
            attach.assert_not_called()
            conn.rollback.assert_called_once()
            conn.commit.assert_not_called()
