"""Tes monitoring tanpa koneksi database."""
import unittest
from datetime import date
from unittest.mock import patch

from monitoring import Monitor


class MonitoringTests(unittest.TestCase):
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
