"""Tes tanpa koneksi database. Gunakan metadata sintetis untuk tes unit."""
import json
import unittest

import sqlglot

import mapping


class MappingTests(unittest.TestCase):
    def setUp(self):
        self.sql = mapping.SQL.read_text(encoding="utf8")

    def test_order(self):
        query = sqlglot.parse(self.sql, read="mysql")[-1]
        names = [item.alias_or_name for item in query.expressions]
        mapping.validate_order(names)
        self.assertEqual(len(names), 79)
        self.assertEqual(names[-2:], ["idGadai", "as_of_date"])

    def test_missing(self):
        with self.assertRaisesRegex(ValueError, "as_of_date"):
            mapping.validate_order(mapping.EXPECTED[:-1])

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "duplikat"):
            mapping.validate_order(mapping.EXPECTED + ["idGadai"])

    def test_reordered(self):
        with self.assertRaisesRegex(ValueError, "Urutan"):
            mapping.validate_order(mapping.EXPECTED[::-1])

    def test_wrong_case(self):
        with self.assertRaisesRegex(ValueError, "produk"):
            mapping.validate_order(["Produk"] + mapping.EXPECTED[1:])

    def test_missing_table(self):
        with self.assertRaisesRegex(ValueError, "trans_payctrl"):
            mapping.build_mapping(self.sql, {"success": True, "tables": {}})

    def test_failed_metadata(self):
        with self.assertRaisesRegex(ValueError, "Tahap 2"):
            mapping.build_mapping(self.sql, {"success": False})

    def test_position_date(self):
        with self.assertRaisesRegex(ValueError, "as_of_date"):
            mapping.build_mapping(self.sql.replace("CAST(@tanggalNext AS DATE)", "CURRENT_DATE"),
                                  {"success": True})

    def test_bad_type(self):
        with self.assertRaisesRegex(ValueError, "belum didukung"):
            mapping.postgres_type("unknown")

    def test_left_join(self):
        query = sqlglot.parse_one("SELECT t.id, p.id AS partner FROM t LEFT JOIN p ON t.id=p.id")
        table = {"columns": [{"column_name": "id", "data_type": "int(11)", "is_nullable": "NO"}]}
        fields = mapping.resolve_select(query, {"t": table, "p": table})
        self.assertFalse(fields["id"].nullable)
        self.assertTrue(fields["partner"].nullable)

    def test_missing_column(self):
        query = sqlglot.parse_one("SELECT t.id FROM t")
        with self.assertRaisesRegex(ValueError, "t.id"):
            mapping.resolve_select(query, {"t": {"columns": []}})

    @unittest.skipUnless(mapping.SCHEMA.is_file(), "Perlu metadata lokal Tahap 2")
    def test_local_mapping(self):
        schema = json.loads(mapping.SCHEMA.read_text(encoding="utf8"))
        report = mapping.build_mapping(self.sql, schema)
        cols = report["columns"]
        self.assertEqual([c["ordinal_position"] for c in cols], list(range(1, 80)))
        self.assertEqual([c["column_name"] for c in cols], mapping.EXPECTED)
        by_name = {c["column_name"]: c for c in cols}
        for name, expected in {
            "idGadai": "INTEGER", "as_of_date": "DATE", "noKtp": "VARCHAR(20)",
            "ovd": "INTEGER", "alamatDomisili": "TEXT", "saldoPokokReal": "NUMERIC",
            "bungaAngsuran": "NUMERIC", "pokokAwal": "NUMERIC", "ltv": "NUMERIC",
            "tglJatuhTempoCicilan": "DATE", "jenisKelamin": "TEXT",
        }.items():
            self.assertEqual(by_name[name]["postgres_type"], expected, name)
        for name in ("idGadai", "as_of_date"):
            self.assertFalse(by_name[name]["nullable"])
        self.assertEqual(by_name["noCif"]["kind"], "alias")
        self.assertEqual(by_name["idGadai"]["kind"], "direct")
        self.assertEqual(by_name["saldoBunga"]["kind"], "expression")
        self.assertEqual(json.loads(json.dumps(report)), report)
