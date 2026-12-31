"""Tes monitoring tanpa koneksi database."""
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from monitoring import Monitor, SourceTotals


class MonitoringTests(unittest.TestCase):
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
