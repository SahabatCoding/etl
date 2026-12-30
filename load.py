"""Satu transaksi COPY per tanggal. Default hanya uji tanpa commit."""
import logging
from contextlib import closing
from time import monotonic

import psycopg
from psycopg import sql

from config import read_config
from create_table import SCHEMA, TABLE
from validate import Validation


class CommitUnknown(Exception):
    """Server belum mengonfirmasi apakah commit berhasil."""


def rollback(connection, report):
    try:
        connection.rollback()
    except Exception:
        logging.error("FAILED | Rollback tidak terkonfirmasi")
        raise
    report.transaction = "ROLLED BACK"
    logging.info("ROLLED BACK | Tidak ada baris baru yang disimpan.")


def commit(connection, report):
    try:
        connection.commit()
    except (Exception, KeyboardInterrupt) as error:
        # Penolakan eksplisit server berbeda dari kehilangan jawaban COMMIT.
        state = getattr(error, "sqlstate", None)
        if state and state.startswith(("23", "40")) and state != "40003":
            rollback(connection, report)
            raise
        raise CommitUnknown from None
    report.transaction = "COMMITTED"
    logging.info("COMMITTED | Posisi %s", report.position)


def copy_batches(names, batches, position, *, dry_run=True, table=TABLE):
    if type(dry_run) is not bool:
        raise ValueError("dry_run harus boolean")
    report = Validation(position)
    target = sql.Identifier(SCHEMA, table)
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        target, sql.SQL(", ").join(map(sql.Identifier, names))
    )
    date_index = names.index("as_of_date")
    options = read_config("POSTGRES")
    options["autocommit"] = False
    with closing(psycopg.connect(**options)) as connection:
        try:
            try:
                with connection.cursor() as cursor:
                    start = monotonic()
                    for rows in batches:
                        report.read_batch(rows, date_index)
                        if report.error:
                            break
                        with cursor.copy(statement) as stream:
                            for row in rows:
                                stream.write_row(row)
                        logging.info("Batch %03d | Baris %d | Total sementara %d | %.2f detik",
                                     report.batch_count, len(rows), report.source, monotonic() - start)
                        start = monotonic()
                    else:
                        report.finish(cursor, target)
            except psycopg.errors.UniqueViolation:
                report.duplicate = True
                report.error = "COPY menolak duplikasi as_of_date dan idGadai"
            except Exception as error:
                step = "COUNT PostgreSQL" if report.complete else "Streaming atau COPY"
                report.error = f"{step} gagal ({type(error).__name__})"
            report.log()
        except BaseException:
            rollback(connection, report)
            raise

        if report.passed and not dry_run:
            commit(connection, report)
        else:
            rollback(connection, report)
    return report
