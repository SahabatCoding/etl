"""Tes lokal tanpa koneksi jaringan dan tanpa kredensial asli."""
import os
import unittest
from unittest.mock import patch

import test_connection as app


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        values = {"POSTGRES_SCHEMA": "bronze_promas"}
        for prefix in ("MYSQL", "POSTGRES"):
            values.update({
                f"{prefix}_HOST": "example.invalid",
                f"{prefix}_USER": "tester",
                f"{prefix}_PASSWORD": "dummy-secret",
                f"{prefix}_PORT": "3306" if prefix == "MYSQL" else "5432",
                f"{prefix}_DATABASE": "source" if prefix == "MYSQL" else "datamart_dev",
            })
        # Pisahkan konfigurasi lama yang diuji dari profil DEV/PROD lokal.
        self.enterContext(patch.dict(os.environ, values, clear=True))
        self.enterContext(patch("config.load_dotenv"))
        self.mysql = self.enterContext(patch.object(app.pymysql, "connect"))
        self.pg = self.enterContext(patch.object(app.psycopg, "connect"))
        for driver in (self.mysql, self.pg):
            self.cursor(driver).fetchone.return_value = (1,)

    @staticmethod
    def cursor(driver):
        return driver.return_value.cursor.return_value.__enter__.return_value

    def run_check(self, expected):
        with self.assertLogs(level="INFO") as log:
            self.assertEqual(app.main(), expected)
        output = " ".join(log.output)
        self.assertNotIn("dummy-secret", output)
        self.assertIn("FAILED" if expected else "SUCCESS", output)

    def test_success(self):
        self.run_check(0)
        for driver in (self.mysql, self.pg):
            self.assertEqual(driver.call_args.kwargs["connect_timeout"], 10)
            self.cursor(driver).execute.assert_called_once_with("SELECT 1")
            driver.return_value.close.assert_called_once()

    def test_invalid_mysql_port(self):
        os.environ["MYSQL_PORT"] = "65536"
        self.run_check(1)
        self.mysql.assert_not_called()
        self.pg.return_value.close.assert_called_once()

    def test_mysql_connection_error(self):
        self.mysql.side_effect = OSError("dummy-secret")
        self.run_check(1)
        self.cursor(self.pg).execute.assert_called_once_with("SELECT 1")

    def test_query_error(self):
        self.cursor(self.mysql).execute.side_effect = RuntimeError("dummy-secret")
        self.run_check(1)
        self.mysql.return_value.close.assert_called_once()
        self.pg.return_value.close.assert_called_once()

    def test_wrong_result(self):
        self.cursor(self.pg).fetchone.return_value = (0,)
        self.run_check(1)
        self.pg.return_value.close.assert_called_once()

    def test_empty_postgres_password(self):
        os.environ["POSTGRES_PASSWORD"] = ""
        self.run_check(0)
        self.assertTrue(self.pg.call_args.kwargs["password"] == "", "Password harus kosong")
        self.pg.return_value.close.assert_called_once()

    def test_empty_mysql_password(self):
        os.environ["MYSQL_PASSWORD"] = ""
        self.run_check(1)
        self.mysql.assert_not_called()
        self.pg.return_value.close.assert_called_once()

    def test_mysql_driver_error(self):
        self.mysql.side_effect = app.pymysql.OperationalError(1045, "dummy-secret")
        with self.assertLogs(level="INFO") as log:
            self.assertEqual(app.main(), 1)
        output = " ".join(log.output)
        self.assertIn("kode MySQL 1045", output)
        self.assertNotIn("dummy-secret", output)
        self.assertIn("PostgreSQL SUCCESS", output)
