"""Periksa tujuan PostgreSQL tanpa membuat atau mengubah tabel."""
import logging

import psycopg

from config import ConfigError, database_env, postgres_schema, read_config


def check():
    options = read_config("POSTGRES")
    schema = postgres_schema()
    with psycopg.connect(**options) as db:
        database, = db.execute("SELECT current_database()").fetchone()
        if database != options["dbname"]:
            raise ConfigError("Database terhubung tidak sesuai konfigurasi")
        row = db.execute("""
            SELECT has_schema_privilege(oid, 'USAGE'), has_schema_privilege(oid, 'CREATE')
            FROM pg_namespace WHERE nspname=%s
        """, (schema,)).fetchone()
        if row is None:
            raise ConfigError("Schema tujuan tidak ditemukan")
        usage, create = row
        tables = db.execute("""
            SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relname IN ('Outstanding','etl_monitoring','cp_Outstanding')
        """, (schema,)).fetchall()
        logging.info("DB_ENV=%s | Database=%s | Schema=%s | USAGE=%s CREATE=%s",
                     database_env(), database, schema, usage, create)
        logging.info("Tabel terdeteksi: %s", ", ".join(r[0] for r in tables) or "belum ada")
        return 0 if usage and create else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    try:
        raise SystemExit(check())
    except (ConfigError, psycopg.Error) as error:
        logging.error("Pemeriksaan gagal (%s). Periksa konfigurasi lokal.", type(error).__name__)
        raise SystemExit(1)
