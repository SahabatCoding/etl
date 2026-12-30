"""Uji integrasi manual Tahap 6 di datamart_dev. Tidak membuka MySQL."""
import logging
from datetime import date

import psycopg

import mapping
from config import read_config
from create_table import load_columns
from load import copy_batches


def run():
    names = [column[0] for column in load_columns(mapping.OUTPUT)]
    position = date(2000, 1, 1)
    ids = [-2000000001, -2000000002, -2000000003]

    def synthetic_row(key):
        data = {"tanggalCair": position, "as_of_date": position, "idGadai": key,
                "produk": "TEST", "pokokAwal": 123.45, "alamatKtp": "Uji\tCOPY\n"}
        return tuple(data.get(name) for name in names)

    def verify_empty():
        with psycopg.connect(**read_config("POSTGRES")) as conn:
            with conn.cursor() as cursor:
                cursor.execute("""
                    SELECT EXISTS (SELECT 1 FROM bronze_promas."Outstanding"
                                   WHERE as_of_date = %s AND "idGadai" = ANY(%s))
                """, (position, ids))
                if cursor.fetchone() != (False,):
                    raise RuntimeError("Kunci uji sudah terisi. Hentikan tanpa menghapus data.")

    a, b, c = map(synthetic_row, ids)
    verify_empty()
    total = copy_batches(names, [[a, b], [c]])
    verify_empty()
    if total != 3:
        raise RuntimeError("Jumlah baris uji tidak sesuai")
    logging.info("PASS - COPY normal, tidak ada sisa baris uji")
    try:
        copy_batches(names, [[a], [b, a, c]])
    except psycopg.errors.UniqueViolation:
        logging.info("Duplikasi batch kedua ditolak sesuai harapan")
    else:
        raise RuntimeError("Duplikasi tidak ditolak")
    finally:
        verify_empty()
    logging.info("PASS - COPY gagal, tidak ada sisa baris uji")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    try:
        run()
    except psycopg.Error as error:
        logging.error("FAILED | %s | %s", type(error).__name__, error.sqlstate)
        raise SystemExit(1) from None
