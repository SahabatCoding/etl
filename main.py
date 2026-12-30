"""ETL Outstanding Tahap 8. Mode uji aktif secara default."""
import logging
from time import monotonic

import mapping
from config import ConfigError, read_batch_config, read_dry_run
from create_table import load_columns
from date_control import check_date
from extract import ColumnMismatch, batches, open_source
from load import CommitUnknown, copy_batches


def main():
    start = monotonic()
    step = "pemeriksaan tanggal"
    try:
        dry_run = read_dry_run()
        logging.info("Mode %s", "DRY_RUN" if dry_run else "COMMIT")
        check = check_date()
        logging.info("%s | Tanggal posisi %s | %s", check.status, check.as_of_date, check.reason)
        if check.status != "READY":
            return 0 if check.status == "SKIP" else 1

        step = "konfigurasi dan mapping"
        size, timeout = read_batch_config()
        names = [column[0] for column in load_columns(mapping.OUTPUT)]
        logging.info("Batch %d | Kolom %d", size, len(names))
        step = "query MySQL"
        with open_source(check.as_of_date, names, timeout) as cursor:
            step = "pembacaan batch dan COPY"
            report = copy_batches(names, batches(cursor, size), check.as_of_date, dry_run=dry_run)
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
    except (ConfigError, ColumnMismatch) as error:
        logging.error("FAILED | %s", error)
    except KeyboardInterrupt:
        logging.warning("FAILED | Dihentikan saat %s", step)
        return 130
    except Exception as error:
        # Error COPY bisa memuat isi baris nasabah. Jangan tulis pesan asli.
        logging.error("FAILED | %s | %s", step, type(error).__name__)
    finally:
        logging.info("Durasi %.2f detik", monotonic() - start)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
