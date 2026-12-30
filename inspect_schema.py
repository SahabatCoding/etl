"""Pemeriksaan metadata Outstanding. Hanya membaca katalog database."""
import json
import logging
from contextlib import closing
from pathlib import Path

import psycopg
import pymysql

from config import ConfigError, read_config, postgres_schema

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "metadata"
SCHEMA = postgres_schema()
TARGET = "Outstanding"


def rows(cursor, sql, params=()):
    cursor.execute(sql, params)
    keys = [field[0].lower() for field in cursor.description]
    return [dict(zip(keys, row)) for row in cursor.fetchall()]


def table_info():
    return {"columns": [], "primary_key": [], "indexes": {}}


def add_index(table, name, column, unique, primary):
    index = table["indexes"].setdefault(name, {"unique": bool(unique), "columns": []})
    index["columns"].append(column)
    if primary:
        table["primary_key"].append(column)


def inspect_mysql(cursor, report):
    # Daftar kolom dari SELECT, JOIN, filter dan subquery pada query Outstanding.
    required = json.loads((ROOT / "outstanding_columns.json").read_text(encoding="utf8"))
    names = tuple(required)
    columns = rows(cursor, """
        SELECT table_name, column_name, ordinal_position, column_type AS data_type,
               character_maximum_length, numeric_precision, numeric_scale,
               is_nullable, column_default, privileges
        FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name IN %s
        ORDER BY table_name, ordinal_position
    """, (names,))
    tables = report["tables"]
    access = {}
    for column in columns:
        name = column.pop("table_name")
        key = (name, column["column_name"].lower())
        access[key] = "select" in column.pop("privileges").lower().split(",")
        if name not in tables:
            tables[name] = table_info()
        tables[name]["columns"].append(column)

    for name, fields in required.items():
        if name not in tables:
            report["errors"].append(f"{name} tidak ditemukan atau tidak terlihat oleh akun ini")
            continue
        for field in fields:
            readable = access.get((name, field.lower()))
            if readable is None:
                report["errors"].append(f"{name}.{field} tidak ditemukan atau tidak terlihat")
            elif not readable:
                report["errors"].append(f"{name}.{field} tidak memiliki izin SELECT")

    indexes = rows(cursor, """
        SELECT table_name, index_name, column_name, non_unique
        FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name IN %s
        ORDER BY table_name, index_name, seq_in_index
    """, (names,))
    for item in indexes:
        name = item["index_name"]
        table = tables.get(item["table_name"])
        if table:
            add_index(table, name, item["column_name"], not item["non_unique"], name == "PRIMARY")


def inspect_postgres(cursor, report):
    cursor.execute("""
        SELECT current_database(), has_schema_privilege(oid, 'USAGE')
        FROM pg_catalog.pg_namespace WHERE nspname = %s
    """, (SCHEMA,))
    schema = cursor.fetchone()
    report["schema"] = SCHEMA
    if not schema or schema[0] != "datamart_dev" or not schema[1]:
        report["errors"].append("datamart_dev.bronze_promas tidak ditemukan atau tidak dapat diakses")
        return

    cursor.execute("""
        SELECT c.oid, c.relkind
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
    """, (SCHEMA, TARGET))
    relation = cursor.fetchone()
    report["target"] = TARGET
    report["target_exists"] = relation is not None
    if relation is None:
        return
    oid, kind = relation
    if kind not in ("r", "p"):
        report["errors"].append(f"{SCHEMA}.{TARGET} bukan tabel")
        return

    table = report["tables"][TARGET] = table_info()
    table["columns"] = rows(cursor, """
        SELECT a.attname AS column_name, a.attnum AS ordinal_position,
               format_type(a.atttypid, a.atttypmod) AS data_type,
               c.character_maximum_length, c.numeric_precision, c.numeric_scale,
               c.is_nullable, c.column_default
        FROM pg_catalog.pg_attribute a
        LEFT JOIN information_schema.columns c
          ON c.table_schema = %s AND c.table_name = %s AND c.column_name = a.attname
        WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
        ORDER BY a.attnum
    """, (SCHEMA, TARGET, oid))
    for column in table["columns"]:
        if column["is_nullable"] is None:
            report["errors"].append(f"{TARGET}.{column['column_name']} metadata tidak dapat diakses")

    indexes = rows(cursor, """
        SELECT i.relname AS index_name, x.indisprimary, x.indisunique, k.pos <= x.indnkeyatts AS is_key,
               COALESCE(a.attname::text, pg_get_indexdef(i.oid, k.pos::int, true)) AS column_name
        FROM pg_catalog.pg_index x
        JOIN pg_catalog.pg_class i ON i.oid = x.indexrelid
        CROSS JOIN LATERAL unnest(x.indkey) WITH ORDINALITY AS k(num, pos)
        LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid = x.indrelid AND a.attnum = k.num
        WHERE x.indrelid = %s
        ORDER BY i.relname, k.pos
    """, (oid,))
    for item in indexes:
        if not item["is_key"]:
            table["indexes"][item["index_name"]].setdefault("include", []).append(item["column_name"])
            continue
        add_index(table, item["index_name"], item["column_name"], item["indisunique"],
                  item["indisprimary"])


def run(prefix, connect, inspect):
    report = {"tables": {}, "errors": []}
    try:
        with closing(connect(**read_config(prefix))) as connection:
            with connection.cursor() as cursor:
                inspect(cursor, report)
    except ConfigError as error:
        report["errors"].append(str(error))
    except Exception as error:
        # Hindari pesan asli driver yang bisa memuat kredensial.
        code = getattr(error, "sqlstate", None)
        if error.args and isinstance(error.args[0], int):
            code = error.args[0]
        report["errors"].append(f"Gagal membaca metadata {prefix}: {type(error).__name__} ({code})")

    report["success"] = not report["errors"]
    for message in report["errors"]:
        logging.error("%s - %s", prefix, message)
    path = OUTPUT / f"{prefix.lower()}_schema.json"
    try:
        OUTPUT.mkdir(exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
        temp.replace(path)
    except (OSError, TypeError, ValueError) as error:
        logging.error("Gagal menyimpan %s (%s)", path.name, type(error).__name__)
        return False
    if report["success"]:
        logging.info("%s SUCCESS - %d tabel, %s", prefix, len(report["tables"]), path.name)
        if report.get("target_exists") is False:
            logging.info('%s."%s" belum ada, dibuat pada Tahap 4', SCHEMA, TARGET)
    return report["success"]


def main():
    mysql_ok = run("MYSQL", pymysql.connect, inspect_mysql)
    postgres_ok = run("POSTGRES", psycopg.connect, inspect_postgres)
    return 0 if mysql_ok and postgres_ok else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
