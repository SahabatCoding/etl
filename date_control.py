"""Kunci tanggal dan pilih READY, SKIP, atau REPLACE."""
import logging
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg

from config import ConfigError, read_config, read_date_config, read_replace
from create_table import SCHEMA, TABLE
from partition import current_day
from retry import Retryable, transient_reason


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


def decide(position, filled, replace):
    if not filled:
        return DateCheck("READY", position, "Siapkan partisi baru")
    if replace:
        return DateCheck("REPLACE", position, "Ganti partisi setelah validasi")
    return DateCheck("SKIP", position, "Data tanggal ini sudah tersedia")


@contextmanager
def locked_date(position, replace, base=TABLE, *, session=False):
    options = read_config("POSTGRES")
    options["autocommit"] = False
    try:
        db = psycopg.connect(**options)
    except Exception as error:
        reason = transient_reason(error)
        if reason:
            raise Retryable(f"{reason}, transaksi belum dimulai") from None
        raise
    with closing(db) as connection:
        try:
            with connection.cursor() as cursor:
                lock = ("SELECT pg_try_advisory_lock(hashtext(%s), %s)" if session else
                        "SELECT pg_try_advisory_xact_lock(hashtext(%s), %s)")
                cursor.execute(lock,
                               (f"{SCHEMA}.{base}", position.toordinal()))
                if cursor.fetchone() != (True,):
                    check = DateCheck("FAILED", position, "Tanggal sedang diproses")
                else:
                    cursor.execute("SET LOCAL lock_timeout = '5s'")
                    cursor.execute("SET LOCAL DateStyle = 'ISO, YMD'")
                    _, filled = current_day(cursor, position, base)
                    check = decide(position, filled, replace)
        except Exception as error:
            reason = transient_reason(error)
            if reason:
                connection.rollback()
                raise Retryable(f"{reason}, pemeriksaan tanggal di-rollback") from None
            raise
        # Commit/rollback di load.py. Tutup koneksi juga melepas kunci saat SKIP.
        yield connection, check


def check_date():
    position = None
    try:
        position = resolve_date()
        with locked_date(position, read_replace()) as (_, check):
            return check
    except (ValueError, Retryable) as error:
        return DateCheck("FAILED", position, str(error))
    except psycopg.Error as error:
        return DateCheck("FAILED", position, f"PostgreSQL {type(error).__name__}")


def main():
    result = check_date()
    failed = result.status == "FAILED"
    logging.log(logging.ERROR if failed else logging.INFO, "%s - %s - %s",
                result.status, result.as_of_date or "tanggal belum tersedia", result.reason)
    return 1 if failed else 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
