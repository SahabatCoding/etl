"""ETL Outstanding V2 Tahap 2. Mode uji aktif secara default."""
import argparse
import logging

from time import monotonic

import psutil

import mapping
from config import ConfigError, read_batch_config, read_dry_run, read_replace
from create_table import ValidationError, load_columns
from date_control import locked_date, resolve_date
from extract import ColumnMismatch, batches, open_source
from load import CommitUnknown, copy_batches


def main(limit=None):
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
        replace = read_replace()
        with locked_date(position, replace) as (connection, check):
            logging.info("%s | Tanggal posisi %s | %s", check.status, position, check.reason)
            if check.status not in ("READY", "REPLACE"):
                return 0 if check.status == "SKIP" else 1

            step = "konfigurasi dan mapping"
            size, timeout = read_batch_config()
            columns = load_columns(mapping.OUTPUT)
            names = [column[0] for column in columns]
            logging.info("Batch %d | Kolom %d", size, len(names))
            step = "query MySQL"
            with open_source(position, names, timeout, limit=limit) as cursor:
                step = "COPY ke staging dan attach"
                report = copy_batches(connection, columns, batches(cursor, size), position,
                                      dry_run=dry_run, replace=check.status == "REPLACE")
        if not report.passed:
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
    except CommitUnknown:
        logging.error("UNKNOWN | Periksa data tanggal %s sebelum menarik ulang. Tidak ada retry otomatis.",
                      check.as_of_date)
        return 2
    except (ConfigError, ColumnMismatch, ValidationError) as error:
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


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="Maksimum baris hasil SELECT khusus dry run")
    raise SystemExit(main(parser.parse_args().limit))
