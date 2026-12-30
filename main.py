"""Uji ETL Outstanding Tahap 7. Jalur ini selalu rollback."""
import logging
from time import monotonic

import mapping
from config import ConfigError, read_batch_config
from create_table import load_columns
from date_control import check_date
from extract import ColumnMismatch, batches, open_source
from load import copy_batches


def main():
    start = monotonic()
    step = "pemeriksaan tanggal"
    try:
        check = check_date()
        logging.info("%s | Tanggal posisi %s | %s", check.status, check.as_of_date, check.reason)
        if check.status != "READY":
            return 0 if check.status == "SKIP" else 1

        step = "konfigurasi dan mapping"
        size, timeout = read_batch_config()
        names = [column[0] for column in load_columns(mapping.OUTPUT)]
        logging.info("Mode uji rollback | Batch %d | Kolom %d", size, len(names))
        step = "query MySQL"
        with open_source(check.as_of_date, names, timeout) as cursor:
            step = "pembacaan batch dan COPY"
            report = copy_batches(names, batches(cursor, size), check.as_of_date)
        logging.info("UJI SELESAI | ROLLBACK, tanpa commit")
        return 0 if report.passed else 1
    except (ConfigError, ColumnMismatch) as error:
        logging.error("FAILED | %s", error)
    except KeyboardInterrupt:
        logging.warning("Dihentikan saat %s", step)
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
