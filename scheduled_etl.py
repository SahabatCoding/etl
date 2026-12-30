"""Jalankan ETL H-1 dari Windows dengan pengaturan khusus proses ini."""
import logging
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parent / "logs"


def cleanup(folder, today):
    for path in folder.iterdir():
        if not re.fullmatch(r"etl_[0-9]{8}\.log", path.name):
            continue
        try:
            stamp = datetime.strptime(path.stem[4:], "%Y%m%d").date()
            if stamp < today - timedelta(days=30) and not path.is_symlink() and path.is_file():
                path.unlink()
        except ValueError:
            continue
        except OSError:
            logging.warning("Log lama tidak bisa dibersihkan")


def run(args):
    if args not in ([], ["--commit"], ["--simulate"]):
        logging.error("Argumen tidak valid. Gunakan tanpa opsi, --simulate atau --commit.")
        return 2
    os.environ.update(DB_ENV="development", APP_ENV="production", DRY_RUN="false" if args == ["--commit"] else "true",
                      REPLACE_PARTITION="false")
    if args == ["--simulate"]:
        from date_control import resolve_date
        logging.info("SIMULASI H-1=%s | Tanpa koneksi database", resolve_date())
        time.sleep(5)  # Beri waktu untuk menguji pemicu kedua.
        return 0
    from main import main
    return main()


def cli(args):
    today = datetime.now().date()
    LOG_DIR.mkdir(exist_ok=True)
    logfile = LOG_DIR / f"etl_{today:%Y%m%d}.log"
    # Hanya pesan aplikasi. Diagnostik driver dapat memuat detail koneksi.
    handlers = [logging.FileHandler(logfile, encoding="utf-8"), logging.StreamHandler()]
    for handler in handlers:
        handler.addFilter(lambda record: record.name == "root")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                        handlers=handlers)
    logging.info("Mulai ETL Windows")
    try:
        cleanup(LOG_DIR, today)
        code = run(args)
    except KeyboardInterrupt:
        code = 130
    except Exception as error:
        logging.error("Peluncuran gagal (%s)", type(error).__name__)
        code = 1
    logging.info("Selesai | Exit code %d", code)
    return code


if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))
