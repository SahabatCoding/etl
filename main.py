"""ETL Outstanding V2 Tahap 3A. Mode uji aktif secara default."""
import argparse
import logging

from time import monotonic

import psutil

import mapping
import monitoring
from config import ConfigError, read_batch_config, read_dry_run, read_replace, read_retry_config, read_flag
from checkpoint import RestartSource, run_batches
from create_table import ValidationError, load_columns
from date_control import locked_date, resolve_date
from extract import ColumnMismatch, batches, open_source
from load import CommitUnknown, copy_batches
from retry import Retryable, run_with_retry, transient_reason


def run_once(position, replace, dry_run, limit):
    with locked_date(position, replace, session=not dry_run) as (connection, check):
        logging.info("%s | Tanggal posisi %s | %s", check.status, position, check.reason)
        if check.status not in ("READY", "REPLACE"):
            return check, None

        size, timeout = read_batch_config()
        columns = load_columns(mapping.OUTPUT)
        names = [column[0] for column in columns]
        logging.info("Batch %d | Kolom %d", size, len(names))
        if not dry_run:
            allow_resume = read_flag("SOURCE_SNAPSHOT_VERIFIED", "false")
            reset = False
            while True:
                failure = None
                count = None
                try:
                    with open_source(position, names, timeout, ordered=True) as cursor:
                        try:
                            count = run_batches(connection, columns, batches(cursor, size), position,
                                                replace=check.status == "REPLACE",
                                                allow_resume=allow_resume, reset=reset)
                        except BaseException as error:
                            failure = error
                            raise
                    from validate import Validation
                    return check, Validation(position, source=count, destination=count,
                                             duplicate=False, complete=True, transaction="COMMITTED")
                except Exception as error:
                    if count is not None:
                        logging.warning("Commit berhasil, penutupan sumber gagal (%s)", type(error).__name__)
                        from validate import Validation
                        return check, Validation(position, source=count, destination=count,
                                                 duplicate=False, complete=True, transaction="COMMITTED")
                    if failure is not None and error is not failure:
                        raise failure from None
                    if isinstance(error, RestartSource):
                        if reset:
                            raise
                        logging.warning("Checkpoint atau sumber berubah | Mulai ulang %s", position)
                        reset = True
                        continue
                    reason = transient_reason(error)
                    if reason:
                        connection.rollback()
                        raise Retryable(f"{reason}, rollback berhasil") from None
                    raise
        loading = False
        failure = None
        try:
            with open_source(position, names, timeout, limit=limit) as cursor:
                loading = True
                try:
                    report = copy_batches(connection, columns, batches(cursor, size), position,
                                          dry_run=dry_run, replace=check.status == "REPLACE")
                except (Retryable, CommitUnknown, KeyboardInterrupt) as error:
                    failure = error
                    raise
        except Exception as error:
            # SSCursor bisa gagal lagi saat menutup stream yang terputus.
            if failure is not None and error is not failure:
                raise failure from None
            # Sesudah COPY dimulai hanya load.py yang mengetahui hasil transaksi.
            if not loading:
                reason = transient_reason(error)
                if reason:
                    connection.rollback()
                    raise Retryable(f"{reason}, rollback sebelum COPY berhasil") from None
            raise
        return check, report


def _execute(limit=None):
    report = None
    start = monotonic()
    step = "pemeriksaan tanggal"
    try:
        dry_run = read_dry_run()
        logging.info("Mode %s", "DRY_RUN" if dry_run else "COMMIT")
        if limit is not None:
            if not dry_run or type(limit) is not int or limit <= 0:
                raise ConfigError("--limit hanya untuk DRY_RUN=true dan harus positif")
            logging.info("Batas hasil uji %d", limit)
        position = resolve_date()
        monitor = monitoring.Monitor(position, dry_run)
        monitoring.active.set(monitor)
        replace = read_replace()
        retries, delay = read_retry_config()
        step = "penarikan dan pemuatan"
        attempt = 0
        def execute_attempt():
            nonlocal attempt
            monitor.start_attempt(attempt)
            attempt += 1
            return run_once(position, replace, dry_run, limit)

        check, report = run_with_retry(position, execute_attempt, retries, delay)
        if report is None:
            if check.status == "SKIP":
                monitor.outcome = "SKIP"
            return 0 if check.status == "SKIP" else 1
        if not report.passed:
            monitor.failure_reason = report.error
            logging.error("FAILED | Validasi gagal | %s", report.transaction)
            return 1
        if dry_run and report.transaction == "ROLLED BACK":
            logging.info("UJI PASSED | ROLLED BACK | Data tidak disimpan")
            return 0
        if not dry_run and report.transaction == "COMMITTED":
            logging.info("SUCCESS | COMMITTED | %d baris", report.source)
            return 0
        logging.error("FAILED | Status transaksi tidak sesuai mode")
        return 1
    except Retryable:
        return 1
    except CommitUnknown:
        logging.error("UNKNOWN | Periksa data tanggal %s sebelum menarik ulang. Tidak ada retry otomatis.",
                      position)
        return 2
    except ValidationError as error:
        if monitoring.active.get() is not None:
            monitoring.active.get().failure_reason = str(error)
        logging.error("FAILED | %s", error)
    except (ConfigError, ColumnMismatch) as error:
        logging.error("FAILED | %s", error)
    except KeyboardInterrupt:
        logging.warning("FAILED | Dihentikan saat %s", step)
        return 130
    except Exception as error:
        # Error COPY bisa memuat isi baris nasabah. Jangan tulis pesan asli.
        logging.error("FAILED | %s | %s", step, type(error).__name__)
    finally:
        elapsed = monotonic() - start
        logging.info("Durasi %.3f detik", elapsed)
        if report and report.complete and elapsed:
            logging.info("Kecepatan %.1f baris/detik", report.source / elapsed)
        try:
            memory = psutil.Process().memory_info()
            logging.info("RAM RSS akhir %.1f MiB", memory.rss / 2**20)
            if hasattr(memory, "peak_wset"):
                logging.info("RAM puncak %.1f MiB", memory.peak_wset / 2**20)
        except psutil.Error:
            logging.warning("Metrik RAM tidak tersedia")
    return 1


def main(limit=None):
    token = monitoring.active.set(None)
    result = 1
    try:
        result = _execute(limit)
        return result
    finally:
        monitor = monitoring.active.get()
        if monitor:
            status = ("UNKNOWN" if result == 2 else
                      getattr(monitor, "outcome", "SUCCESS") if result == 0 else "FAILED")
            monitor.update(status=status, message={
                "FAILED": getattr(monitor, "failure_reason", None) or "Proses gagal atau dihentikan. Periksa log aman.",
                "UNKNOWN": "Periksa data tujuan dan checkpoint sebelum mengulang."
            }.get(status))
            monitor.close()
        monitoring.active.reset(token)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Maksimum baris hasil SELECT khusus dry run")
    raise SystemExit(main(parser.parse_args().limit))
