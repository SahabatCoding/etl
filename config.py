"""Konfigurasi koneksi dan tanggal posisi ETL."""
import os
from pathlib import Path
from threading import TIMEOUT_MAX

from dotenv import load_dotenv


class ConfigError(ValueError):
    """Hanya memuat nama variabel, tanpa nilai kredensial."""


def load_environment():
    load_dotenv(Path(__file__).with_name(".env"), interpolate=False, encoding="utf-8-sig")


def read_date_config():
    load_environment()
    mode = os.getenv("APP_ENV", "").strip()
    if mode not in ("development", "production"):
        raise ConfigError("APP_ENV harus development atau production")
    return mode, os.getenv("AS_OF_DATE", ""), os.getenv("TIMEZONE", "").strip()


def read_config(prefix):
    load_environment()

    def required(field):
        key = f"{prefix}_{field}"
        value = os.getenv(key)
        if not value or not value.strip():
            raise ConfigError(f"{key} belum diisi")
        return value

    port = required("PORT")
    if not (port.isascii() and port.isdigit() and len(port) <= 5 and 1 <= int(port) <= 65535):
        raise ConfigError(f"{prefix}_PORT harus berupa angka 1-65535")

    database = required("DATABASE")
    if prefix == "POSTGRES":
        if database != "datamart_dev" or required("SCHEMA") != "bronze_promas":
            raise ConfigError("Periksa POSTGRES_DATABASE dan POSTGRES_SCHEMA di .env.example")

    return {
        "host": required("HOST"),
        "port": int(port),
        "dbname" if prefix == "POSTGRES" else "database": database,
        "user": required("USER"),
        "password": os.getenv("POSTGRES_PASSWORD", "") if prefix == "POSTGRES" else required("PASSWORD"),
        "connect_timeout": 10,
        "autocommit": True,
    }


def read_batch_config():
    load_environment()

    def positive_int(key):
        value = os.getenv(key, "").strip()
        if not value.isascii() or not value.isdigit() or int(value) < 1:
            raise ConfigError(f"{key} harus bilangan bulat positif")
        return int(value)

    return positive_int("BATCH_SIZE"), positive_int("MYSQL_READ_TIMEOUT")


def read_flag(key, default):
    load_environment()
    value = os.getenv(key, default)
    if value not in ("true", "false"):
        raise ConfigError(f"{key} harus true atau false")
    return value == "true"


def read_dry_run():
    return read_flag("DRY_RUN", "true")


def read_replace():
    return read_flag("REPLACE_PARTITION", "false")


def read_retry_config():
    enabled = read_flag("RETRY_ENABLED", "true")

    def number(key, default, minimum):
        raw = os.getenv(key, default).strip()
        if not raw.isascii() or not raw.isdigit() or len(raw) > 9 or int(raw) < minimum:
            raise ConfigError(f"{key} harus bilangan bulat minimal {minimum}")
        return int(raw)

    retries = number("MAX_RETRIES", "3", 0)
    delay = number("RETRY_DELAY", "30", 1)
    # Batasi eksponen sebelum menghitung jeda terakhir.
    if retries and (retries > int(TIMEOUT_MAX).bit_length() or delay * 2 ** (retries - 1) > TIMEOUT_MAX):
        raise ConfigError("Jeda terakhir terlalu besar. Kurangi MAX_RETRIES atau RETRY_DELAY")
    return (retries if enabled else 0), delay
