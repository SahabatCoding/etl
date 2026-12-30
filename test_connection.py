"""Uji kedua database secara terpisah tanpa membaca tabel."""
import logging
from contextlib import closing

import psycopg
import pymysql

from config import ConfigError, read_config


def check_connection(name, prefix, connect):
    step = "membaca konfigurasi"
    try:
        options = read_config(prefix)
        step = "membuka koneksi"
        with closing(connect(**options)) as connection:
            step = "menjalankan SELECT 1"
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                if cursor.fetchone() != (1,):
                    logging.error("%s FAILED - hasil SELECT 1 tidak sesuai", name)
                    return False
            step = "menutup koneksi"
    except ConfigError as error:
        logging.error("%s FAILED - %s", name, error)
        return False
    except Exception as error:
        # Pesan asli driver bisa berisi informasi sensitif.
        detail = type(error).__name__
        if isinstance(error, pymysql.MySQLError) and error.args and isinstance(error.args[0], int):
            detail += f", kode MySQL {error.args[0]}"
        logging.error("%s FAILED - gagal %s (%s)", name, step, detail)
        return False

    logging.info("%s SUCCESS - SELECT 1 = 1, koneksi ditutup", name)
    return True


def main():
    mysql_ok = check_connection("MySQL", "MYSQL", pymysql.connect)
    postgres_ok = check_connection("PostgreSQL", "POSTGRES", psycopg.connect)
    return 0 if mysql_ok and postgres_ok else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())

