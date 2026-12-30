"""Uji transaksi di tabel khusus dengan data sintetis, tanpa koneksi MySQL."""
import logging
from datetime import date
from uuid import uuid4

import psycopg
from psycopg import sql

import mapping
from config import read_config
from create_table import SCHEMA, create_statement, load_columns
from partition import ensure_day
from date_control import locked_date
from load import copy_batches


def run():
    columns = load_columns(mapping.OUTPUT)
    names = [column[0] for column in columns]
    table = "etl_test_" + uuid4().hex[:12]
    target = sql.Identifier(SCHEMA, table)
    position = date(2000, 1, 2)
    previous = date(2000, 1, 1)

    def row(day, key):
        data = {"tanggalCair": day, "as_of_date": day, "idGadai": key,
                "produk": "TEST", "pokokAwal": 123.45, "alamatKtp": "Uji\tCOPY\n"}
        return tuple(data.get(name) for name in names)

    # Koneksi pemeriksa terpisah dari transaksi COPY. Tabel TEMP tidak terlihat
    # lintas koneksi, jadi buat tabel unik dan hapus hanya tabel milik tes ini.
    with psycopg.connect(**read_config("POSTGRES")) as observer:
        observer.execute(create_statement(columns, table))
        try:
            with observer.transaction(), observer.cursor() as cur:
                ensure_day(cur, previous, parent=table, base=table)
            observer.execute(sql.SQL(
                'INSERT INTO {} (as_of_date, "tanggalCair", "idGadai") VALUES (%s, %s, 1)'
            ).format(target), (previous, previous))

            def verify(expected):
                with observer.cursor() as cursor:
                    cursor.execute(sql.SQL(
                        'SELECT as_of_date, "idGadai" FROM {} ORDER BY 1, 2'
                    ).format(target))
                    if cursor.fetchall() != [(previous, 1)] + [(position, key) for key in expected]:
                        raise RuntimeError("Isi tabel uji berbeda dari hasil yang diharapkan")

            a, b, c = (row(position, key) for key in (1, 2, 3))
            cases = [
                ("uji tanpa commit", [[a, b], [c]], True, True),
                ("duplikat antarbatch", [[a], [b, a, c]], False, False),
                ("tanggal salah", [[a], [row(previous, 4)]], False, False),
                ("commit dua batch", [[a, b], [c]], False, True),
            ]
            for label, batches, dry_run, passed in cases:
                logging.info("Skenario: %s", label)
                with locked_date(position, False, table) as (connection, check):
                    if check.status != "READY":
                        raise RuntimeError("Tanggal uji tidak siap")
                    result = copy_batches(connection, columns, batches, position, dry_run=dry_run, base=table)
                committed = passed and not dry_run
                verify([1, 2, 3] if committed else [])
                expected = "COMMITTED" if committed else "ROLLED BACK"
                if result.passed != passed or result.transaction != expected:
                    raise RuntimeError(f"Hasil tidak sesuai untuk {label}")
                if not passed and not (result.duplicate or result.wrong_dates):
                    raise RuntimeError("Penyebab kegagalan tidak sesuai")
                logging.info("PASS | %s | Data tanggal lain tetap utuh", label)
        finally:
            observer.execute(sql.SQL("DROP TABLE {}").format(target))
            logging.info("Tabel uji terpisah sudah dihapus")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    try:
        run()
    except psycopg.Error as error:
        logging.error("FAILED | %s | %s", type(error).__name__, error.sqlstate)
        raise SystemExit(1) from None
