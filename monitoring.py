"""Riwayat ETL memakai koneksi autocommit terpisah."""
import logging
from contextvars import ContextVar
from time import monotonic

import psycopg
from psycopg import sql

from config import read_config, postgres_schema

active = ContextVar("etl_monitor", default=None)


def ensure_monitoring(executor, table):
    executor.execute(sql.SQL("""
        CREATE TABLE IF NOT EXISTS {} (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job_name text NOT NULL, as_of_date date NOT NULL, dry_run boolean NOT NULL,
            start_time timestamptz NOT NULL DEFAULT now(), end_time timestamptz,
            duration_seconds double precision, total_rows bigint NOT NULL DEFAULT 0,
            total_batch bigint NOT NULL DEFAULT 0, retry_count integer NOT NULL DEFAULT 0,
            status text NOT NULL, error_message text
        )
    """).format(table))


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

    def update(self, *, rows=None, batches=None, retries=None, status=None, message=None):
        if self.id is None:
            return
        try:
            self.db.execute(sql.SQL("""
                UPDATE {} SET
                    total_rows=COALESCE(%s,total_rows), total_batch=COALESCE(%s,total_batch),
                    retry_count=COALESCE(%s,retry_count), status=COALESCE(%s,status),
                    error_message=%s,
                    end_time=CASE WHEN %s THEN now() ELSE end_time END,
                    duration_seconds=%s WHERE id=%s
            """).format(self.table), (rows, batches, retries, status, message, status is not None,
                  monotonic() - self.started, self.id))
        except Exception as error:
            self.warn(error)

    def close(self):
        if self.db is not None:
            try:
                self.db.close()
            except Exception as error:
                self.warn(error)


def progress(rows, batches):
    monitor = active.get()
    if monitor:
        monitor.update(rows=rows, batches=batches)
