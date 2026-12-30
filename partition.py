"""Pembuatan dan verifikasi partisi harian dalam transaksi pemanggil."""
import argparse
from datetime import date, timedelta

import psycopg
from psycopg import sql

from config import read_config
from create_table import SCHEMA, TABLE, ValidationError, parent_oid, relation


def qualified(name):
    return sql.Identifier(SCHEMA, name)


def day_name(day, base=TABLE):
    return f"{base}_{day.isoformat().replace('-', '')}"


def check_partition(cursor, parent_id, name, day):
    cursor.execute("""
        SELECT i.inhparent, c.relkind, pg_get_expr(c.relpartbound, c.oid)
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        LEFT JOIN pg_inherits i ON i.inhrelid = c.oid
        WHERE n.nspname = %s AND c.relname = %s
    """, (SCHEMA, name))
    upper = day + timedelta(days=1)
    expected = f"FOR VALUES FROM ('{day}') TO ('{upper}')"
    if cursor.fetchone() != (parent_id, "r", expected):
        raise ValidationError(f"{name}: induk atau batas partisi tidak sesuai")


def ensure_day(cursor, day, *, parent=TABLE, base=TABLE):
    cursor.execute("SET LOCAL DateStyle = 'ISO, YMD'")
    parent_id = parent_oid(cursor, parent)
    if parent_id is None:
        raise ValidationError(f"Induk {parent} belum tersedia")
    name = day_name(day, base)
    if relation(cursor, name) is None:
        cursor.execute(sql.SQL(
            "CREATE TABLE {} PARTITION OF {} FOR VALUES FROM ({}) TO ({})"
        ).format(qualified(name), qualified(parent), sql.Literal(day),
                 sql.Literal(day + timedelta(days=1))))
    check_partition(cursor, parent_id, name, day)
    return name


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tanggal", type=date.fromisoformat)
    args = parser.parse_args()
    try:
        with psycopg.connect(**read_config("POSTGRES")) as db, db.transaction(), db.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout = '5s'")
            name = ensure_day(cur, args.tanggal)
        print(f"Partisi siap: {name}")
    except (ValueError, psycopg.Error) as exc:
        parser.error(str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
