"""Periksa tabel sesuai DB_ENV. --apply menyiapkan tabel dengan konfirmasi khusus produksi."""
import argparse
import logging
import os
import socket
from itertools import zip_longest

import psycopg
from psycopg import sql

import mapping
from checkpoint import checkpoint_table, ensure_checkpoint
from config import ConfigError, database_env, postgres_schema, read_config
from create_table import KEY, SCHEMA, TABLE, ValidationError, create_statement, load_columns, relation
from monitoring import SOURCE_COLUMNS, STAGING_COLUMNS, ensure_monitoring
from partition import qualified

# Nama, tipe PostgreSQL, boleh NULL, default, mode identity.
STAMP = "TIMESTAMP WITH TIME ZONE"
LEGACY_MONITOR = [
    ("id", "BIGINT", False, None, "a"),
    ("job_name", "TEXT", False, None, ""),
    ("as_of_date", "DATE", False, None, ""),
    ("dry_run", "BOOLEAN", False, None, ""),
    ("start_time", STAMP, False, "now()", ""),
    ("end_time", STAMP, True, None, ""),
    ("duration_seconds", "DOUBLE PRECISION", True, None, ""),
    ("total_rows", "BIGINT", False, "0", ""),
    ("total_batch", "BIGINT", False, "0", ""),
    ("retry_count", "INTEGER", False, "0", ""),
    ("status", "TEXT", False, None, ""),
    ("error_message", "TEXT", True, None, ""),
]
SOURCE_MONITOR = LEGACY_MONITOR + [(n, t, True, None, "") for n, t in SOURCE_COLUMNS]
MONITOR = SOURCE_MONITOR + [(n, t, True, None, "") for n, t in STAGING_COLUMNS]
CHECKPOINT = [(field, kind, False, None, "") for field, kind in (
    ("position", "DATE"), ("stage", "TEXT"), ("batch", "BIGINT"), ("last_id", "BIGINT"),
    ("total", "BIGINT"), ("digest", "TEXT"), ("version", "TEXT"), ("status", "TEXT")
)]


def addresses(host):
    return {entry[4][0] for entry in socket.getaddrinfo(host, None)}


def verify_target(cur, options, mode):
    if mode != database_env() or SCHEMA != postgres_schema():
        raise ConfigError("Profil atau schema berubah. Jalankan ulang dari proses baru.")
    info = cur.connection.info
    if info.hostaddr not in addresses(options["host"]) or info.port != options["port"]:
        raise ConfigError("Alamat koneksi berbeda dari host atau port yang dipilih")
    if mode == "production":
        dev = os.getenv("POSTGRES_DEV_HOST") or os.getenv("POSTGRES_HOST")
        if not dev or info.hostaddr in addresses(dev):
            raise ConfigError("Host produksi tidak bisa dibedakan dari development")
    cur.execute("""
        SELECT current_database(), current_user, has_schema_privilege(oid, 'USAGE'),
               has_schema_privilege(oid, 'CREATE')
        FROM pg_catalog.pg_namespace WHERE nspname=%s
    """, (SCHEMA,))
    if cur.fetchone() != (options["dbname"], options["user"], True, True):
        raise ValidationError("Periksa database, akun, schema dan hak USAGE serta CREATE")
    logging.info("Profil %s | Host, port, database, akun, schema dan hak akses sesuai", mode)


def validate(cur, name, expected, key, parent):
    obj = relation(cur, name)
    kind = ("p", "RANGE (as_of_date)") if parent else ("r", None)
    if not obj or obj[1:] != kind:
        raise ValidationError(f"{name} harus berupa " + ("induk RANGE (as_of_date)" if parent else "tabel biasa"))
    oid = obj[0]
    cur.execute("""
        SELECT relpersistence, relispartition FROM pg_class WHERE oid=%s
    """, (oid,))
    if cur.fetchone() != ("p", False):
        raise ValidationError(f"{name} harus permanen dan bukan anak partisi")
    cur.execute("""
        SELECT a.attname, format_type(a.atttypid,a.atttypmod), NOT a.attnotnull,
               pg_get_expr(d.adbin, d.adrelid), a.attidentity
        FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
        WHERE a.attrelid=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum
    """, (oid,))
    actual = [(n, t.upper().replace("CHARACTER VARYING", "VARCHAR"), null, default, ident)
              for n, t, null, default, ident in cur.fetchall()]
    for i, (want, got) in enumerate(zip_longest(expected, actual), 1):
        if want is None or got is None:
            raise ValidationError(f"{name} jumlah kolom {len(actual)}, seharusnya {len(expected)}")
        for label, a, b in zip(("nama", "tipe", "nullable", "default", "identity"), want, got):
            if a != b:
                raise ValidationError(f"{name} kolom {i} ({want[0]}), {label} harus {a!r}")
    cur.execute("""
        SELECT c.contype, ARRAY(
            SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY k(num,pos)
            JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.num ORDER BY k.pos
        ), c.condeferrable, i.indisvalid
        FROM pg_constraint c JOIN pg_index i ON i.indexrelid=c.conindid
        WHERE c.conrelid=%s AND c.contype IN ('p','u')
    """, (oid,))
    if cur.fetchall() != [("u" if parent else "p", list(key), False, True)]:
        raise ValidationError(f"{name} membutuhkan {'UNIQUE' if parent else 'PRIMARY KEY'} {key}")
    return oid


def prepare(cur, columns, *, apply=False, base=TABLE, monitor="etl_monitoring"):
    specs = {
        base: ([(*col, None, "") for col in columns], KEY, True),
        monitor: (MONITOR, ("id",), False),
        checkpoint_table(base): (CHECKPOINT, ("position",), False),
    }
    cur.execute("SET LOCAL lock_timeout = '5s'")
    cur.execute("SET LOCAL search_path = pg_catalog")
    # Periksa semua objek lama sebelum menjalankan DDL pertama.
    missing = []
    upgrade = False
    for name, spec in specs.items():
        if relation(cur, name) is None:
            missing.append(name)
        else:
            try:
                validate(cur, name, *spec)
            except ValidationError as error:
                if name != monitor or not apply:
                    raise
                for previous in (SOURCE_MONITOR, LEGACY_MONITOR):
                    try:
                        validate(cur, monitor, previous, ("id",), False)
                        break
                    except ValidationError:
                        continue
                else:
                    raise error from None
                upgrade = True
    if upgrade:
        ensure_monitoring(cur, qualified(monitor))
        logging.info("Kolom monitoring diperbarui di %s", monitor)
    if missing and not apply:
        raise ValidationError("Belum tersedia: " + ", ".join(missing))
    for name in missing:
        if name == base:
            cur.execute(create_statement(columns, base))
        elif name == monitor:
            ensure_monitoring(cur, qualified(monitor))
        else:
            ensure_checkpoint(cur, base)
    ids = {}
    for name, spec in specs.items():
        ids[name] = validate(cur, name, *spec)
        logging.info("%s | %d kolom sesuai", name, len(spec[0]))
    return ids, missing


def run(apply=False):
    mode = database_env()
    options = read_config("POSTGRES")
    logging.info("DB_ENV=%s | Host=%s | Port=%s | Database=%s | Schema=%s",
                 mode, options["host"], options["port"], options["dbname"], SCHEMA)
    if apply and mode == "production":
        logging.warning("Anda akan membuat tabel atau memperbarui struktur monitoring di PRODUCTION.")
        try:
            answer = input("Ketik PRODUCTION untuk melanjutkan: ")
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer != "PRODUCTION":
            raise ConfigError("Konfirmasi dibatalkan. Tidak ada perubahan.")
    columns = load_columns(mapping.OUTPUT)
    with psycopg.connect(**options) as db, db.transaction(), db.cursor() as cur:
        if not apply:
            cur.execute("SET TRANSACTION READ ONLY")
        verify_target(cur, options, mode)
        ids, created = prepare(cur, columns, apply=apply)
    logging.info("Transaksi selesai | Dibuat %d tabel", len(created))
    with psycopg.connect(**options) as db, db.transaction(), db.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        verify_target(cur, options, mode)
        verified, _ = prepare(cur, columns)
        if verified != ids:
            raise ValidationError("Identitas tabel berubah setelah transaksi")
        for name in verified:
            cur.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(qualified(name)))
            filled = cur.fetchone()[0]
            logging.info("%s | %s", name, "berisi data" if filled else "kosong")
            if name in created and filled:
                raise ValidationError(f"{name} baru dibuat tetapi sudah berisi data")
    logging.info("SUCCESS | Verifikasi koneksi kedua selesai")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Buat tabel yang belum ada dan perbarui monitoring")
    try:
        run(parser.parse_args().apply)
    except (ConfigError, ValidationError) as error:
        logging.error("FAILED | %s", error)
        raise SystemExit(1)
    except (psycopg.Error, OSError) as error:
        logging.error("FAILED | %s | SQLSTATE %s", type(error).__name__, getattr(error, "sqlstate", None))
        raise SystemExit(1)
