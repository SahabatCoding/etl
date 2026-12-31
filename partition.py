"""Pembuatan dan verifikasi partisi harian dalam transaksi pemanggil."""
import argparse
import logging
from time import monotonic
from uuid import uuid4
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


def current_day(cursor, day, base=TABLE):
    parent = parent_oid(cursor, base)
    if not parent:
        raise ValidationError("Induk tidak ditemukan")
    name = day_name(day, base)
    existing = relation(cursor, name)
    if not existing:
        return None, False
    check_partition(cursor, parent, name, day)
    cursor.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(qualified(name)))
    return existing[0], cursor.fetchone()[0]


def attach(cursor, base, name, day):
    cursor.execute(sql.SQL(
        "ALTER TABLE {} ATTACH PARTITION {} FOR VALUES FROM ({}) TO ({})"
    ).format(qualified(base), qualified(name), sql.Literal(day),
             sql.Literal(day + timedelta(days=1))))


def publish(cursor, stage, day, expected_count, *, replace, base=TABLE):
    started = monotonic()
    name = day_name(day, base)
    # Tahan kunci DDL hanya saat pertukaran. Baca ulang kondisi sebelum DETACH.
    cursor.execute(sql.SQL("LOCK TABLE ONLY {} IN ACCESS EXCLUSIVE MODE").format(qualified(base)))
    if relation(cursor, name):
        cursor.execute(sql.SQL("LOCK TABLE ONLY {} IN ACCESS EXCLUSIVE MODE").format(qualified(name)))
    old_id, filled = current_day(cursor, day, base)
    if filled and not replace:
        raise ValidationError("Partisi sudah berisi data. Replace tidak diminta.")
    backup = None
    if old_id:
        backup = f"{name}_bak_{uuid4().hex[:16]}"
        cursor.execute(sql.SQL("ALTER TABLE {} DETACH PARTITION {}").format(
            qualified(base), qualified(name)))
        cursor.execute(sql.SQL("ALTER TABLE {} RENAME TO {}").format(
            qualified(name), sql.Identifier(backup)))
        if relation(cursor, backup)[0] != old_id:
            raise ValidationError("Backup tidak sesuai")
    stage_id = relation(cursor, stage)[0]
    cursor.execute(sql.SQL("ALTER TABLE {} RENAME TO {}").format(
        qualified(stage), sql.Identifier(name)))
    attach(cursor, base, name, day)
    check_partition(cursor, parent_oid(cursor, base), name, day)
    cursor.execute(sql.SQL(
        "SELECT tableoid, count(*) FROM {} WHERE as_of_date = %s GROUP BY tableoid"
    ).format(qualified(base)), (day,))
    if cursor.fetchall() != [(stage_id, expected_count)]:
        raise ValidationError("Verifikasi hasil melalui induk gagal")
    logging.info("Attach dan verifikasi %.3f detik", monotonic() - started)
    return backup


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
