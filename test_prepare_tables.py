"""Tes persiapan tabel tanpa akses jaringan."""
import unittest
from unittest.mock import Mock, patch

import prepare_tables as app


class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.cur = Mock()
        self.enterContext(patch.object(app, "relation", return_value=(1, "r", None)))
        self.cur.fetchone.return_value = ("p", False)
        self.columns = [("id", "BIGINT", False, None, "a")]

    def test_monitor_column_mismatches(self):
        for row in [("wrong", "bigint", False, None, "a"), ("id", "integer", False, None, "a"),
                    ("id", "bigint", True, None, "a"), ("id", "bigint", False, "1", "a"),
                    ("id", "bigint", False, None, "")]:
            self.cur.fetchall.return_value = [row]
            with self.subTest(row=row), self.assertRaises(app.ValidationError):
                app.validate(self.cur, "monitor", self.columns, ("id",), False)

    def test_bad_key(self):
        self.cur.fetchall.side_effect = [self.columns, [("u", ["id"], False, True)]]
        with self.assertRaisesRegex(app.ValidationError, "PRIMARY KEY"):
            app.validate(self.cur, "monitor", self.columns, ("id",), False)

    def test_plain_parent_rejected(self):
        with self.assertRaisesRegex(app.ValidationError, "RANGE"):
            app.validate(self.cur, app.TABLE, [], app.KEY, True)

    def test_no_apply_does_not_create(self):
        app.relation.return_value = None
        with self.assertRaisesRegex(app.ValidationError, "Belum tersedia"):
            app.prepare(self.cur, [])
        self.assertTrue(all(c.args[0].startswith("SET LOCAL") for c in self.cur.execute.call_args_list))

    def test_host_guard(self):
        self.cur.connection.info.hostaddr = "127.0.0.1"
        self.cur.connection.info.port = 5432
        with patch.object(app, "database_env", return_value="production"), \
                patch.object(app, "postgres_schema", return_value=app.SCHEMA), \
                patch.dict(app.os.environ, POSTGRES_DEV_HOST="127.0.0.1"), \
                self.assertRaisesRegex(app.ConfigError, "Host produksi"):
            app.verify_target(self.cur, {"host": "127.0.0.1", "port": 5432}, "production")
        self.cur.execute.assert_not_called()

    def test_access_denied(self):
        self.cur.connection.info.hostaddr = "127.0.0.1"
        self.cur.connection.info.port = 5432
        self.cur.fetchone.return_value = ("db", "user", True, False)
        with patch.object(app, "database_env", return_value="development"), \
                patch.object(app, "postgres_schema", return_value=app.SCHEMA), \
                self.assertRaisesRegex(app.ValidationError, "CREATE"):
            app.verify_target(self.cur, {"host": "127.0.0.1", "port": 5432, "dbname": "db",
                                         "user": "user"}, "development")
