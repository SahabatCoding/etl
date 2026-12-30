"""Tahap 5: hanya READY yang boleh dilanjutkan ke penarikan."""
import logging
from contextlib import closing
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg

from config import ConfigError, read_config, read_date_config


class DateCheck(NamedTuple):
    status: str
    as_of_date: date | None
    reason: str


def resolve_date():
    mode, manual, timezone = read_date_config()
    if mode == "development":
        try:
            result = date.fromisoformat(manual)
        except ValueError:
            raise ConfigError("AS_OF_DATE wajib berupa tanggal valid YYYY-MM-DD") from None
        if result.isoformat() != manual:
            raise ConfigError("Format AS_OF_DATE harus YYYY-MM-DD")
        return result

    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError("TIMEZONE tidak valid. Contoh yang benar: Asia/Jakarta") from None
    return datetime.now(zone).date() - timedelta(days=1)


def check_date():
    position = None
    try:
        position = resolve_date()
        with closing(psycopg.connect(**read_config("POSTGRES"))) as connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT EXISTS (
                        SELECT 1 FROM bronze_promas."Outstanding" WHERE as_of_date = %s
                    )
                """, (position,))
                row = cursor.fetchone()
    except ConfigError as error:
        return DateCheck("FAILED", position, str(error))
    except psycopg.Error as error:
        # Pesan mentah driver bisa berisi detail koneksi.
        reason = f"PostgreSQL {type(error).__name__}"
        if error.sqlstate:
            reason += f" (SQLSTATE {error.sqlstate})"
        return DateCheck("FAILED", position, reason)

    if not row or not isinstance(row[0], bool):
        return DateCheck("FAILED", position, "Hasil EXISTS tidak valid")
    if row[0]:
        return DateCheck("SKIP", position, "Data tanggal ini sudah tersedia")
    return DateCheck("READY", position, "Tanggal siap ditarik")


def main():
    result = check_date()
    failed = result.status == "FAILED"
    logging.log(logging.ERROR if failed else logging.INFO, "%s - %s - %s",
                result.status, result.as_of_date or "tanggal belum tersedia", result.reason)
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
