"""Tes monitoring tanpa koneksi database."""
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import Mock, patch

from psycopg import sql
import monitoring

from monitoring import Monitor, SourceTotals


class MonitoringTests(unittest.TestCase):
    def test_staging_single_query(self):
        cursor = Mock()
        cursor.fetchone.return_value = (3, Decimal("2.15"), 0, None, 0, 3, 3)
        monitor = Mock()
        token = monitoring.active.set(monitor)
        self.addCleanup(monitoring.active.reset, token)
        monitoring.record_staging(cursor, sql.Identifier("test", "stage"), date(2026, 1, 1))
        cursor.execute.assert_called_once()
        query = cursor.execute.call_args.args[0].as_string()
        self.assertIn('FROM "test"."stage"', query)
        self.assertIn("IS DISTINCT FROM", query)
        self.assertIn('COUNT(DISTINCT "idGadai")', query)
        self.assertEqual(query.count("SUM("), 3)
        monitor.update.assert_called_once_with(staging=(3, Decimal("2.15"), 0, None))

    def test_retry_clears_previous_totals(self):
        monitor = Mock()
        Monitor.start_attempt(monitor, 1)
        monitor.update.assert_called_once_with(retries=1, rows=0, batches=0,
                                               source=(None,) * 4, staging=(None,) * 4)

    def test_source_per_batch(self):
        totals = SourceTotals(["saldoBunga", "saldoPokok", "pokokAwal"])
        self.assertEqual(totals.snapshot(), (0, None, None, None))
        totals.add([(None, 0.1, 0), (None, 0.2, None)])
        self.assertEqual(totals.snapshot(), (2, 0, Decimal("0.30"), None))
        totals.add([(0, None, 20), (None, Decimal("-0.15"), 30)])
        self.assertEqual(totals.snapshot(), (4, 50, Decimal("0.15"), 0))
        totals.add([(Decimal("1.01"), None, None)])
        self.assertEqual(totals.snapshot(), (5, 50, Decimal("0.15"), Decimal("1.01")))

    def test_failure_is_safe(self):
        with patch("monitoring.read_config", side_effect=ValueError("secret")), self.assertLogs(level="WARNING") as logs:
            monitor = Monitor(date(2026, 1, 1), True)
            monitor.update(status="FAILED")
            monitor.close()
        self.assertNotIn("secret", str(logs.output))

    def test_update_failure_does_not_raise(self):
        with patch("monitoring.read_config", return_value={}), patch("monitoring.psycopg.connect") as connect:
            monitor = Monitor(date(2026, 1, 1), False)
            connect.return_value.execute.side_effect = RuntimeError("secret")
            with self.assertLogs(level="WARNING") as logs:
                monitor.update(status="SUCCESS")
            self.assertNotIn("secret", str(logs.output))
            monitor.close()
