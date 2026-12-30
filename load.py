"""Tahap 6 selalu mengakhiri transaksi COPY dengan rollback."""
import logging
from contextlib import closing
from time import monotonic

import psycopg
from psycopg import sql

from config import read_config
from create_table import SCHEMA, TABLE


def copy_batches(names, batches):
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(SCHEMA, TABLE), sql.SQL(", ").join(map(sql.Identifier, names))
    )
    options = read_config("POSTGRES")
    options["autocommit"] = False
    total = 0
    start = monotonic()
    with closing(psycopg.connect(**options)) as connection:
        try:
            with connection.cursor() as cursor:
                for number, rows in enumerate(batches, 1):
                    with cursor.copy(statement) as stream:
                        for row in rows:
                            stream.write_row(row)
                    total += len(rows)
                    logging.info("Batch %03d | Baris %d | Total sementara %d | %.2f detik",
                                 number, len(rows), total, monotonic() - start)
        finally:
            connection.rollback()
            logging.info("ROLLBACK selesai. Tidak ada baris yang disimpan permanen.")
    return total
