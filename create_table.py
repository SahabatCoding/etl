"""V2: buat atau validasi induk Outstanding tanpa mengubah tabel V1."""
import json
import logging
from contextlib import closing
from itertools import zip_longest

import psycopg
from psycopg import sql

import mapping
from config import ConfigError, read_config, postgres_schema

SCHEMA = postgres_schema()
TABLE = "Outstanding"
KEY = ("as_of_date", "idGadai")
REQUIRED = {"tanggalCair": "DATE", "idGadai": "INTEGER", "as_of_date": "DATE"}


class ValidationError(ValueError):
    pass


def load_columns(path):
    try:
        data = json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError) as error:
        raise ValidationError(f"{path.name} tidak bisa dibaca ({error}). Jalankan mapping.py.") from error

    rows = data.get("columns") if isinstance(data, dict) else None
    if not isinstance(rows, list) or len(rows) != len(mapping.EXPECTED):
        raise ValidationError("Mapping harus berisi 79 kolom")

    columns = []
    for pos, (name, row) in enumerate(zip(mapping.EXPECTED, rows), 1):
        if (not isinstance(row, dict) or row.get("column_name") != name
                or row.get("ordinal_position") != pos):
            raise ValidationError(f"Kolom ke-{pos} seharusnya {name}")
        try:
            # Hanya tipe dari daftar yang didukung Tahap 3 boleh masuk ke SQL.
            kind = mapping.postgres_type(row["mysql_type"])
        except (KeyError, AttributeError, ValueError) as error:
            raise ValidationError(f"{name}: tipe MySQL tidak valid") from error
        if row.get("postgres_type") != kind or REQUIRED.get(name, kind) != kind:
            raise ValidationError(f"{name}: tipe PostgreSQL harus {REQUIRED.get(name, kind)}")
        nullable = name not in REQUIRED
        if row.get("nullable") is not nullable:
            raise ValidationError(f"{name}: nullable harus {nullable}")
        columns.append((name, kind, nullable))
    return columns


def create_statement(columns, table=TABLE, *, partitioned=True):
    definitions = [
        sql.SQL("{} {}{}").format(sql.Identifier(name), sql.SQL(kind),
                                  sql.SQL("" if nullable else " NOT NULL"))
        for name, kind, nullable in columns
    ]
    definitions.append(sql.SQL("UNIQUE ({})").format(sql.SQL(", ").join(map(sql.Identifier, KEY))))
    statement = sql.SQL("CREATE TABLE {} ({})").format(
        sql.Identifier(SCHEMA, table), sql.SQL(", ").join(definitions)
    )
    if partitioned:
        statement += sql.SQL(" PARTITION BY RANGE (as_of_date)")
    return statement


def relation(cursor, table=TABLE):
    cursor.execute("""
        SELECT c.oid, c.relkind, pg_get_partkeydef(c.oid)
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
    """, (SCHEMA, table))
    return cursor.fetchone()


def parent_oid(cursor, table=TABLE):
    row = relation(cursor, table)
    if row is None:
        return None
    if row[1] == "r":
        raise ValidationError(f"{table} masih tabel biasa. Gunakan migrate_v1.py.")
    if row[1:] != ("p", "RANGE (as_of_date)"):
        raise ValidationError(f"{table} bukan induk RANGE (as_of_date)")
    return row[0]


def validate_table(cursor, oid, expected):
    cursor.execute("""
        SELECT attname, pg_catalog.format_type(atttypid, atttypmod), NOT attnotnull
        FROM pg_catalog.pg_attribute
        WHERE attrelid = %s AND attnum > 0 AND NOT attisdropped
        ORDER BY attnum
    """, (oid,))
    actual = [(name, kind.upper().replace("CHARACTER VARYING", "VARCHAR"), nullable)
              for name, kind, nullable in cursor.fetchall()]
    errors = []
    for pos, (want, found) in enumerate(zip_longest(expected, actual), 1):
        if want != found:
            errors.append(f"Kolom {pos} (nama, tipe, nullable): harapan {want}, aktual {found}")

    cursor.execute("""
        SELECT ARRAY(
            SELECT a.attname::text
            FROM unnest(c.conkey) WITH ORDINALITY AS k(num, pos)
            JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.num
            ORDER BY k.pos
        )
        FROM pg_catalog.pg_constraint c
        WHERE c.conrelid = %s AND c.contype = 'u'
    """, (oid,))
    keys = [tuple(row[0]) for row in cursor.fetchall()]
    if keys != [KEY]:
        errors.append(f"UNIQUE seharusnya {[KEY]}, aktual {keys}")
    if errors:
        raise ValidationError("\n".join(errors))


def ensure_table(columns):
    options = read_config("POSTGRES")
    options["autocommit"] = False
    with closing(psycopg.connect(**options)) as connection:
        try:
            with connection.cursor() as cursor:
                oid = parent_oid(cursor)
                created = oid is None
                if created:
                    cursor.execute(create_statement(columns))
                    oid = parent_oid(cursor)
                    if oid is None:
                        raise ValidationError("Tabel baru tidak ditemukan di katalog PostgreSQL")
                validate_table(cursor, oid, columns)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    return created


def main():
    try:
        columns = load_columns(mapping.OUTPUT)
        created = ensure_table(columns)
    except (ValidationError, ConfigError) as error:
        logging.error("FAILED - %s", error)
        return 1
    except psycopg.Error as error:
        logging.error("FAILED - PostgreSQL %s (SQLSTATE %s)", type(error).__name__, error.sqlstate)
        return 1
    status = "dibuat" if created else "sudah ada"
    logging.info('SUCCESS - %s."%s" %s, %d kolom dan UNIQUE %s sesuai', SCHEMA, TABLE,
                 status, len(columns), KEY)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
