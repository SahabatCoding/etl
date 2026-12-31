"""Riwayat ETL memakai koneksi autocommit terpisah."""
import logging
from contextvars import ContextVar
from decimal import Decimal, localcontext
from time import monotonic

import psycopg
from psycopg import sql

from config import read_config, postgres_schema

active = ContextVar("etl_monitor", default=None)
SOURCE_COLUMNS = (
    ("source_count", "BIGINT"),
    ("source_sum_pokok_awal", "NUMERIC"),
    ("source_sum_saldo_pokok", "NUMERIC"),
    ("source_sum_saldo_bunga", "NUMERIC"),
)
LEGACY_NAMES = ("id", "job_name", "as_of_date", "dry_run", "start_time", "end_time",
                "duration_seconds", "total_rows", "total_batch", "retry_count",
                "status", "error_message")


class SourceTotals:
    """Akumulasi satu percobaan dari baris MySQL, termasuk prefix saat resume."""

    def __init__(self, names):
        self.indexes = [names.index(n) for n in ("pokokAwal", "saldoPokok", "saldoBunga")]
        self.count = 0
        self.sums = [None, None, None]

    def add(self, rows):
        self.count += len(rows)
        with localcontext() as ctx:
            # Cukup untuk seluruh rentang DOUBLE MySQL dan jumlah baris BIGINT.
            ctx.prec = 660
            for i, index in enumerate(self.indexes):
                total = self.sums[i]
                for row in rows:
                    value = row[index]
                    if value is not None:
                        amount = Decimal(str(value))
                        total = amount if total is None else total + amount
                self.sums[i] = total

    def snapshot(self):
        return (self.count, *self.sums)


def ensure_monitoring(executor, table):
    executor.execute(sql.SQL("""
        CREATE TABLE IF NOT EXISTS {} (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job_name text NOT NULL, as_of_date date NOT NULL, dry_run boolean NOT NULL,
            start_time timestamptz NOT NULL DEFAULT now(), end_time timestamptz,
            duration_seconds double precision, total_rows bigint NOT NULL DEFAULT 0,
            total_batch bigint NOT NULL DEFAULT 0, retry_count integer NOT NULL DEFAULT 0,
            status text NOT NULL, error_message text,
            source_count bigint, source_sum_pokok_awal numeric,
            source_sum_saldo_pokok numeric, source_sum_saldo_bunga numeric
        )
    """).format(table))
    result = executor.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(table))
    if tuple(c.name for c in result.description) == LEGACY_NAMES:
        additions = sql.SQL(", ").join(
            sql.SQL("ADD COLUMN IF NOT EXISTS {} {}").format(sql.Identifier(n), sql.SQL(t))
            for n, t in SOURCE_COLUMNS
        )
        executor.execute(sql.SQL("ALTER TABLE {} {}").format(table, additions))


class Monitor:
    def __init__(self, day, dry_run, *, table="etl_monitoring"):
        self.db = None
        self.id = None
        self.started = monotonic()
        self.table = sql.Identifier(postgres_schema(), table)
        try:
            options = read_config("POSTGRES")
            options["autocommit"] = True
            self.db = psycopg.connect(**options)
            with self.db.transaction():
                self.db.execute("SET LOCAL lock_timeout = '5s'")
                ensure_monitoring(self.db, self.table)
            self.id = self.db.execute(sql.SQL("""
                INSERT INTO {} (job_name,as_of_date,dry_run,status)
                VALUES ('Outstanding',%s,%s,'RUNNING') RETURNING id
            """).format(self.table), (day, dry_run)).fetchone()[0]
        except Exception as error:
            self.warn(error)

    @staticmethod
    def warn(error):
        logging.warning("Monitoring gagal (%s). Periksa riwayat ETL.", type(error).__name__)

    def update(self, *, rows=None, batches=None, retries=None, status=None, message=None,
               source=None):
        if self.id is None:
            return
        try:
            # Reset boleh menulis NULL. Perubahan status saja mempertahankan total.
            totals = sql.SQL("") if source is None else sql.SQL("""
                source_count=%s, source_sum_pokok_awal=%s,
                source_sum_saldo_pokok=%s, source_sum_saldo_bunga=%s,
            """)
            self.db.execute(sql.SQL("""
                UPDATE {} SET
                    {}
                    total_rows=COALESCE(%s,total_rows), total_batch=COALESCE(%s,total_batch),
                    retry_count=COALESCE(%s,retry_count), status=COALESCE(%s,status),
                    error_message=%s,
                    end_time=CASE WHEN %s THEN now() ELSE end_time END,
                    duration_seconds=%s WHERE id=%s
            """).format(self.table, totals), (*(source or ()), rows, batches, retries, status, message, status is not None,
                  monotonic() - self.started, self.id))
        except Exception as error:
            self.warn(error)

    def close(self):
        if self.db is not None:
            try:
                self.db.close()
            except Exception as error:
                self.warn(error)


def progress(rows, batches, totals):
    monitor = active.get()
    if monitor:
        monitor.update(rows=rows, batches=batches, source=totals.snapshot())
