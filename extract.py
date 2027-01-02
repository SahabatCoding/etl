"""Baca satu hasil SELECT Outstanding secara bertahap."""
import logging
from contextlib import closing, contextmanager
from time import monotonic

import pymysql

import mapping
from config import read_config


class ColumnMismatch(ValueError):
    pass


@contextmanager
def open_source(position, names, timeout, *, limit=None, ordered=False):
    setup, _, query = mapping.SQL.read_text(encoding="utf8").partition(";")
    if setup.strip() != "SET @tanggalNext := ?" or not query.strip():
        raise ValueError("Format SQL Outstanding berubah")
    if ordered:
        query = 'SELECT * FROM (' + query.strip().removesuffix(";") + ') AS src ORDER BY src.`idGadai`'
    if limit is not None:
        if type(limit) is not int or limit <= 0:
            raise ValueError("Batas hasil tidak valid")
        query = query.rstrip().removesuffix(";") + f"\nLIMIT {limit}"
    options = read_config("MYSQL")
    options.update(read_timeout=timeout, cursorclass=pymysql.cursors.SSCursor)
    with closing(pymysql.connect(**options)) as connection:
        cursor = connection.cursor()
        try:
            # Beri server waktu mengirim hasil saat klien sibuk COPY ke PostgreSQL.
            # Hanya untuk sesi ini. Jangan turunkan timeout bawaan server.
            cursor.execute("SET SESSION net_write_timeout = GREATEST(@@session.net_write_timeout, %s)",
                           (min(timeout, 3600),))
            # SQLGlot membaca tanda ?, sedangkan PyMySQL memakai parameter %s.
            cursor.execute(setup.replace("?", "%s"), (position,))
            start = monotonic()
            cursor.execute(query)
            logging.info("SELECT MySQL sampai metadata hasil %.3f detik", monotonic() - start)
            actual = [col[0] for col in cursor.description or ()]
            if actual != names:
                raise ColumnMismatch("Jumlah, nama, kapitalisasi atau urutan kolom tidak sesuai mapping")
            yield cursor
        finally:
            # Koneksi ini khusus untuk satu SELECT. Buang hasil yang tersisa
            # agar finalizer PyMySQL tidak mencoba membaca socket yang putus.
            for result in (cursor._result, connection._result):
                if result is not None and result.unbuffered_active:
                    result.unbuffered_active = False
                    result.connection = None
            cursor.connection = None


def batches(cursor, size):
    while rows := cursor.fetchmany(size):
        yield rows
