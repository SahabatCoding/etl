"""Satu transaksi COPY per tanggal. Default hanya uji tanpa commit."""
import logging
from time import monotonic

import psycopg
import monitoring
from psycopg import sql

from create_table import TABLE, ValidationError
from partition import publish, qualified
from staging import create_staging
from validate import Validation
from retry import Retryable, transient_reason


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
            reason = transient_reason(error)
            if reason:
                raise Retryable(f"{reason}, commit ditolak dan rollback berhasil") from None
            raise
        raise CommitUnknown from None
    report.transaction = "COMMITTED"
    logging.info("COMMITTED | Posisi %s", report.position)


def copy_batches(connection, columns, batches, position, *, dry_run=True, replace=False, base=TABLE):
    if type(dry_run) is not bool or type(replace) is not bool:
        raise ValueError("Mode transaksi harus boolean")
    if connection.autocommit:
        raise ValueError("COPY membutuhkan transaksi")
    report = Validation(position)
    names = [col[0] for col in columns]
    date_index = names.index("as_of_date")
    totals = monitoring.SourceTotals(names)
    retry_reason = None
    backup = None
    finalizing = False
    step = "Persiapan staging"
    try:
        try:
            with connection.cursor() as cursor:
                stage = create_staging(cursor, position, columns, base)
                target = qualified(stage)
                statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    target, sql.SQL(", ").join(map(sql.Identifier, names))
                )
                step = "Streaming atau COPY"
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
                    totals.add(rows)
                    monitoring.progress(report.source, report.batch_count, totals)
                    start = monotonic()
                else:
                    finalizing = True
                    if not report.source:
                        monitoring.progress(0, 0, totals)
                    step = "COUNT dan SUM PostgreSQL"
                    report.finish(cursor, target, totals)
                if report.passed:
                    step = "Attach dan verifikasi induk"
                    backup = publish(cursor, stage, position, report.source, replace=replace, base=base)
                    logging.info("ATTACH terverifikasi dalam transaksi | %s", position)
        except psycopg.errors.UniqueViolation:
            report.duplicate = True
            report.error = "COPY menolak duplikasi as_of_date dan idGadai"
        except ValidationError as error:
            report.error = str(error)
        except Exception as error:
            report.error = f"{step} gagal ({type(error).__name__})"
            if not report.wrong_dates and not report.duplicate:
                retry_reason = transient_reason(error)
        report.log()
    except BaseException:
        rollback(connection, report)
        raise
    if report.passed and not dry_run:
        commit(connection, report)
        if backup:
            logging.info("Backup partisi lama: %s", backup)
    else:
        rollback(connection, report)
        if retry_reason:
            raise Retryable(f"{step}: {retry_reason}, rollback berhasil")
    if finalizing:
        logging.info("Finalisasi sampai %s %.3f detik", report.transaction, monotonic() - start)
    return report
