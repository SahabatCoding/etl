"""Simulasi Tahap 4 tanpa akses database atau metadata produksi."""
import json
import unittest
from unittest.mock import MagicMock, patch

import create_table as app


class TableTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for pos, name in enumerate(app.mapping.EXPECTED, 1):
            kind = app.REQUIRED.get(name, "VARCHAR(20)")
            self.rows.append(dict(column_name=name, ordinal_position=pos,
                                  mysql_type="int" if kind == "INTEGER" else kind.lower(),
                                  postgres_type=kind, nullable=name not in app.REQUIRED))
        self.path = self.enterContext(patch.object(app.mapping, "OUTPUT"))
        self.path.read_text.side_effect = lambda **kw: json.dumps({"columns": self.rows})
        self.config = self.enterContext(patch.object(app, "read_config", return_value={"autocommit": True}))
        self.connect = self.enterContext(patch.object(app.psycopg, "connect"))
        self.conn = self.connect.return_value
        self.cursor = self.conn.cursor.return_value.__enter__.return_value
        self.cursor.fetchone.return_value = (42, "p", "RANGE (as_of_date)")
        self.actual = [(r["column_name"], r["postgres_type"].replace("VARCHAR", "character varying"),
                        r["nullable"]) for r in self.rows]
        self.keys = [(["as_of_date", "idGadai"],)]
        self.cursor.fetchall.side_effect = [self.actual, self.keys]

    def failed(self, message):
        with self.assertLogs(level="ERROR") as logs:
            self.assertEqual(app.main(), 1)
        self.assertIn("FAILED", logs.output[0])
        self.assertIn(message, logs.output[0])
        self.conn.commit.assert_not_called()

    def statements(self):
        return [call.args[0] for call in self.cursor.execute.call_args_list]

    def test_create(self):
        self.cursor.fetchone.side_effect = [None, (42, "p", "RANGE (as_of_date)")]
        self.assertEqual(app.main(), 0)
        self.config.assert_called_once_with("POSTGRES")
        self.connect.assert_called_once_with(autocommit=False)
        ddl = self.statements()[1].as_string()
        self.assertIn('CREATE TABLE "bronze_promas"."Outstanding"', ddl)
        self.assertIn("PARTITION BY RANGE (as_of_date)", ddl)
        self.assertIn('UNIQUE ("as_of_date", "idGadai")', ddl)
        self.assertEqual(ddl.count("NOT NULL"), 3)
        self.conn.commit.assert_called_once()
        self.conn.rollback.assert_not_called()
        self.conn.close.assert_called_once()

    def test_existing(self):
        self.assertEqual(app.main(), 0)
        self.assertTrue(all(s.strip().startswith("SELECT") for s in self.statements()))
        self.conn.commit.assert_called_once()
        self.conn.close.assert_called_once()

    def test_existing_mismatch(self):
        self.actual[0] = ("Produk", "text", False)
        self.failed("Produk")
        self.assertTrue(all(s.strip().startswith("SELECT") for s in self.statements()))
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()

    def test_rollback_after_create(self):
        self.cursor.fetchone.side_effect = [None, (42, "p", "RANGE (as_of_date)")]
        self.keys.clear()
        self.failed("UNIQUE")
        self.assertIn("CREATE TABLE", self.statements()[1].as_string())
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()

    def test_duplicate_constraints(self):
        self.keys.append(self.keys[0])
        self.failed("UNIQUE")

    def test_wrong_key_order(self):
        self.keys[0][0].reverse()
        self.failed("UNIQUE")

    def test_view(self):
        self.cursor.fetchone.return_value = (42, "v")
        self.failed("bukan induk")
        self.assertEqual(len(self.statements()), 1)

    def test_driver_error(self):
        self.cursor.execute.side_effect = app.psycopg.Error("secret")
        self.failed("SQLSTATE")
        self.conn.rollback.assert_called_once()
        self.conn.close.assert_called_once()

    def test_missing_mapping(self):
        self.path.read_text.side_effect = FileNotFoundError()
        self.failed("tidak bisa dibaca")
        self.connect.assert_not_called()

    def test_wrong_count(self):
        self.rows.pop()
        self.failed("79 kolom")
        self.connect.assert_not_called()

    def test_invalid_type(self):
        self.rows[0]["postgres_type"] = "invalid"
        self.failed("produk")
        self.connect.assert_not_called()

    def test_nullable_key(self):
        self.rows[-1]["nullable"] = True
        self.failed("as_of_date")
        self.connect.assert_not_called()

    def test_reordered(self):
        self.rows.reverse()
        self.failed("Kolom ke-1")
        self.connect.assert_not_called()
