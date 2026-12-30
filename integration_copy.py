"""Uji integrasi manual Tahap 7 di datamart_dev. Tidak membuka MySQL."""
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
                                   WHERE as_of_date = %s)
                """, (position,))
                if cursor.fetchone() != (False,):
                    raise RuntimeError("Tanggal uji sudah terisi. Hentikan tanpa menghapus data.")

    a, b, c = map(synthetic_row, ids)
    verify_empty()
    try:
        result = copy_batches(names, [[a, b], [c]], position)
        if not result.passed or (result.source, result.destination, result.batch_count) != (3, 3, 2):
            raise RuntimeError("Validasi dalam transaksi tidak sesuai")
    finally:
        verify_empty()
    logging.info("PASS - 3 baris terbaca sebelum rollback, tidak ada sisa baris uji")

    logging.info("Uji negatif: batch kedua harus ditolak karena duplikasi")
    try:
        result = copy_batches(names, [[a], [b, a, c]], position)
        if result.passed or not result.duplicate or result.batch_count != 2:
            raise RuntimeError("Duplikasi antarbatch tidak terdeteksi")
    finally:
        verify_empty()
    logging.info("PASS - duplikasi antarbatch ditolak, tidak ada sisa baris uji")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    try:
        run()
    except psycopg.Error as error:
        logging.error("FAILED | %s | %s", type(error).__name__, error.sqlstate)
        raise SystemExit(1) from None
