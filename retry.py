"""Retry satu tanggal dari batch pertama setelah transaksi aman diulang."""
import logging
from time import sleep

import psycopg
import pymysql


class Retryable(Exception):
    """Sinyal internal. Hanya berisi alasan aman untuk log."""


def transient_reason(error):
    if isinstance(error, pymysql.OperationalError) and error.args:
        code = error.args[0]
        if code in (1205, 1213, 2006, 2013, 2055):
            return f"MySQL {code}"
        if code == 2003 and isinstance(getattr(error, "original_exception", None),
                                       (TimeoutError, ConnectionError)):
            return "Koneksi MySQL sementara gagal"
    if isinstance(error, psycopg.Error):
        if error.sqlstate in ("08001", "08006", "40001", "40P01", "55P03", "57P03"):
            return f"PostgreSQL SQLSTATE {error.sqlstate}"
        if isinstance(error, psycopg.errors.ConnectionTimeout):
            return "Timeout koneksi PostgreSQL"
    if isinstance(error, (TimeoutError, ConnectionResetError, ConnectionRefusedError,
                          ConnectionAbortedError, BrokenPipeError)):
        return type(error).__name__
    return None


def run_with_retry(position, operation, retries, delay, *, on_attempt=None):
    """Mulai dari nol retry. Siapkan monitoring sebelum mengambil lock tiap percobaan."""
    for retry_count in range(retries + 1):
        logging.info("Posisi %s | Percobaan %d/%d", position, retry_count + 1, retries + 1)
        if on_attempt is not None:
            on_attempt(retry_count)
        try:
            return operation()
        except Retryable as error:
            if retry_count == retries:
                logging.error("FAILED | Posisi %s | Percobaan %d | %s | Tidak ada retry tersisa",
                              position, retry_count + 1, error)
                raise
            wait = delay * 2 ** retry_count
            logging.warning("Posisi %s | Retry %d/%d | %s | Tunggu %d detik",
                            position, retry_count + 1, retries, error, wait)
        # Seluruh context manager percobaan sebelumnya sudah ditutup.
        sleep(wait)
