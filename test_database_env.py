"""Pilihan tujuan PostgreSQL tanpa koneksi jaringan."""
import os
import unittest
from unittest.mock import patch

import config


class DatabaseEnvTests(unittest.TestCase):
    def setUp(self):
        values = {"DB_ENV": "development", "APP_ENV": "production"}
        for prefix, db, schema in [("POSTGRES_DEV", "dev", "dev_schema"),
                                   ("POSTGRES_PROD", "prod", "prod_schema")]:
            for key, value in dict(HOST="localhost", PORT="5432", DATABASE=db,
                                   SCHEMA=schema, USER="tester", PASSWORD="").items():
                values[prefix + "_" + key] = value
        self.enterContext(patch.dict(os.environ, values, clear=True))
        self.enterContext(patch("config.load_environment"))

    def test_selection(self):
        self.assertEqual(config.read_config("POSTGRES")["dbname"], "dev")
        os.environ["DB_ENV"] = "production"
        self.assertEqual(config.read_config("POSTGRES")["dbname"], "prod")
        self.assertEqual(config.postgres_schema(), "prod_schema")
        self.assertEqual(config.read_date_config()[0], "production")

    def test_invalid_or_incomplete(self):
        os.environ["DB_ENV"] = "unknown"
        with self.assertRaises(config.ConfigError):
            config.read_config("POSTGRES")
        os.environ["DB_ENV"] = "production"
        del os.environ["POSTGRES_PROD_HOST"]
        with self.assertRaises(config.ConfigError):
            config.read_config("POSTGRES")
