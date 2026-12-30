"""Uji pemeriksaan skema tanpa database atau kredensial asli."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import inspect_schema as app


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.cursor = MagicMock()
        self.report = {"tables": {}, "errors": []}

    def test_mysql_missing_and_denied(self):
        columns = [{"table_name": "tblarea", "column_name": "IDAREA", "privileges": "update"}]
        with patch.object(app, "rows", side_effect=[columns, []]):
            app.inspect_mysql(self.cursor, self.report)
        errors = " ".join(self.report["errors"])
        self.assertIn("tblarea.idArea tidak memiliki izin SELECT", errors)
        self.assertIn("tblarea.namaArea tidak ditemukan", errors)
        self.assertIn("trans_pembayarancicilan tidak ditemukan", errors)

    def test_missing_schema(self):
        self.cursor.fetchone.return_value = None
        app.inspect_postgres(self.cursor, self.report)
        self.assertTrue(self.report["errors"])

    def test_missing_target_allowed(self):
        self.cursor.fetchone.side_effect = [("datamart_dev", True), None]
        app.inspect_postgres(self.cursor, self.report)
        self.assertFalse(self.report["target_exists"])
        self.assertFalse(self.report["errors"])
        self.assertEqual(self.cursor.execute.call_args.args[1], ("bronze_promas", "Outstanding"))

    def test_existing_target(self):
        self.cursor.fetchone.side_effect = [("datamart_dev", True), (42, "p")]
        fields = ["as_of_date", "idGadai"]
        columns = [{"column_name": field, "is_nullable": "NO"} for field in fields]
        indexes = [dict(index_name="pk", column_name=field, indisprimary=True,
                        indisunique=True, is_key=True) for field in fields]
        with patch.object(app, "rows", side_effect=[columns, indexes]):
            app.inspect_postgres(self.cursor, self.report)
        table = self.report["tables"]["Outstanding"]
        self.assertEqual(table["primary_key"], fields)
        self.assertEqual(table["indexes"]["pk"]["columns"], fields)

    def test_close_and_json(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(app, "OUTPUT", Path(folder)),
            patch.object(app, "read_config", return_value={}),
        ):
            connect = MagicMock()
            self.assertTrue(app.run("MYSQL", connect, MagicMock()))
            with self.assertLogs(level="ERROR") as log:
                self.assertFalse(app.run("MYSQL", connect, MagicMock(side_effect=OSError("secret"))))
            self.assertEqual(connect.return_value.close.call_count, 2)
            text = (Path(folder) / "mysql_schema.json").read_text(encoding="utf8")
            self.assertFalse(json.loads(text)["success"])
            self.assertNotIn("secret", text + str(log.output))
