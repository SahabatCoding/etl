"""Tahap 7 memvalidasi hasil COPY sebelum rollback."""
import logging
from contextlib import closing
from time import monotonic

import psycopg
from psycopg import sql

from config import read_config
from create_table import SCHEMA, TABLE
from validate import Validation


def copy_batches(names, batches, position):
    report = Validation(position)
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(SCHEMA, TABLE), sql.SQL(", ").join(map(sql.Identifier, names))
    )
    date_index = names.index("as_of_date")
    options = read_config("POSTGRES")
    options["autocommit"] = False
    start = monotonic()
    with closing(psycopg.connect(**options)) as connection:
        try:
            with connection.cursor() as cursor:
                for rows in batches:
                    report.read_batch(rows, date_index)
                    if report.error:
                        break
                    with cursor.copy(statement) as stream:
                        for row in rows:
                            stream.write_row(row)
                    logging.info("Batch %03d | Baris %d | Total sementara %d | %.2f detik",
                                 report.batch_count, len(rows), report.source, monotonic() - start)
                else:
                    # Gunakan cursor COPY yang sama agar baris belum commit terlihat.
                    report.finish(cursor)
        except psycopg.errors.UniqueViolation:
            report.duplicate = True
            report.error = "COPY menolak duplikasi as_of_date dan idGadai"
        except Exception as error:
            step = "COUNT PostgreSQL" if report.complete else "Streaming atau COPY"
            report.error = f"{step} gagal ({type(error).__name__})"
        finally:
            connection.rollback()
            logging.info("ROLLBACK selesai. Tidak ada baris yang disimpan permanen.")
    report.log()
    return report
