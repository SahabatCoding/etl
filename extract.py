"""Baca satu hasil SELECT Outstanding secara bertahap."""
from contextlib import closing, contextmanager

import pymysql

import mapping
from config import read_config


class ColumnMismatch(ValueError):
    pass


@contextmanager
def open_source(position, names, timeout):
    setup, _, query = mapping.SQL.read_text(encoding="utf8").partition(";")
    if setup.strip() != "SET @tanggalNext := ?" or not query.strip():
        raise ValueError("Format SQL Outstanding berubah")
    options = read_config("MYSQL")
    options.update(read_timeout=timeout, cursorclass=pymysql.cursors.SSCursor)
    with closing(pymysql.connect(**options)) as connection:
        with connection.cursor() as cursor:
            # SQLGlot membaca tanda ?, sedangkan PyMySQL memakai parameter %s.
            cursor.execute(setup.replace("?", "%s"), (position,))
            cursor.execute(query)
            actual = [col[0] for col in cursor.description or ()]
            if actual != names:
                raise ColumnMismatch("Jumlah, nama, kapitalisasi atau urutan kolom tidak sesuai mapping")
            yield cursor


def batches(cursor, size):
    while rows := cursor.fetchmany(size):
        yield rows
