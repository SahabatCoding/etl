"""V4 #26. Simulasikan MySQL putus di batch 10 dengan PostgreSQL development asli."""
import os
from contextlib import nullcontext
from datetime import date
from functools import partial
from time import sleep
from unittest.mock import patch
from uuid import uuid4

import psycopg
import pymysql
from psycopg import sql

import load
import main
import mapping
import monitoring
from config import database_env, read_config
from create_table import SCHEMA, create_statement, load_columns
from date_control import locked_date
from partition import ensure_day, qualified


DAY = date(2000, 1, 2)
SIZE = 50_000
TOTAL = 20 * SIZE


class SyntheticSource:
    def __init__(self, names, disconnect):
        values = dict(as_of_date=DAY, tanggalCair=DAY, produk="TEST",
                      pokokAwal=100, saldoPokok=80, saldoBunga=5)
        template = tuple(values.get(name) for name in names)
        index = names.index("idGadai")
        self.left = template[:index]
        self.right = template[index + 1:]
        self.disconnect = disconnect
        self.delivered = 0

    def fetchmany(self, size):
        assert size == SIZE
        if self.disconnect and self.delivered == 9 * SIZE:
            raise pymysql.OperationalError(2013, "Simulasi koneksi sumber terputus")
        if self.delivered == TOTAL:
            return []
        start = self.delivered + 1
        self.delivered += size
        return [self.left + (key,) + self.right for key in range(start, self.delivered + 1)]


def verify_restart(observer, base, history):
    parent = qualified(base)
    sources = []
    run_ids = []
    rollback = load.rollback
    confirmed = []

    def observe_rollback(connection, report):
        rollback(connection, report)
        confirmed.append(connection.info.transaction_status)

    def open_source(position, names, timeout, **options):
        assert position == DAY
        with locked_date(DAY, False, base) as (_, check):
            assert check.status == "FAILED" and check.reason == "Tanggal sedang diproses"
        progress = observer.execute(sql.SQL("""
            SELECT id, retry_count, total_rows, total_batch, source_count, staging_count
            FROM {}
        """).format(history)).fetchall()
        assert len(progress) == 1
        assert progress[0][1:] == (len(sources), 0, 0, None, None)
        run_ids.append(progress[0][0])
        source = SyntheticSource(names, disconnect=not sources)
        sources.append(source)
        return nullcontext(source)

    def before_retry(seconds):
        assert seconds == 1
        assert confirmed == [psycopg.pq.TransactionStatus.IDLE]
        assert observer.execute(sql.SQL("SELECT count(*) FROM {}").format(parent)).fetchone() == (0,)
        assert observer.execute(sql.SQL("""
            SELECT total_batch, total_rows, source_count FROM {}
        """).format(history)).fetchall() == [(9, 450_000, 450_000)]
        with locked_date(DAY, False, base) as (_, check):
            assert check.status == "READY"
        assert not observer.execute("""
            SELECT 1 FROM pg_class WHERE relnamespace=%s::regnamespace
            AND starts_with(relname, %s)
        """, (SCHEMA, "stg_" + base + "_")).fetchone()
        print("PASS sebelum retry | 9 batch | 0 baris di induk | lock dilepas")
        sleep(seconds)

    with patch("main.open_source", open_source), patch("load.rollback", observe_rollback), \
            patch("retry.sleep", side_effect=before_retry) as wait:
        code = main.main()
    assert code == 0
    wait.assert_called_once_with(1)
    assert [source.delivered for source in sources] == [9 * SIZE, TOTAL]
    assert run_ids[0] == run_ids[1]
    expected = (TOTAL, TOTAL * 100, TOTAL * 80, TOTAL * 5)
    actual = observer.execute(sql.SQL("""
        SELECT count(*), sum("pokokAwal"), sum("saldoPokok"), sum("saldoBunga"),
               min(as_of_date), max(as_of_date), min("idGadai"), max("idGadai"),
               count(DISTINCT "idGadai") FROM {}
    """).format(parent)).fetchone()
    assert actual == (*expected, DAY, DAY, 1, TOTAL, TOTAL)
    jobs = observer.execute(sql.SQL("""
        SELECT id, status, retry_count, total_batch, total_rows,
               source_count, source_sum_pokok_awal, source_sum_saldo_pokok, source_sum_saldo_bunga,
               staging_count, staging_sum_pokok_awal, staging_sum_saldo_pokok, staging_sum_saldo_bunga
        FROM {}
    """).format(history)).fetchall()
    assert jobs == [(run_ids[0], "SUCCESS", 1, 20, TOTAL, *expected, *expected)]
    print("PASS satu run | 1 retry | 20 batch | COUNT dan SUM", actual[:4])


def verify_skip(observer, base, history):
    day = date(2000, 1, 3)

    def fill_date(seconds):
        with observer.transaction(), observer.cursor() as cur:
            ensure_day(cur, day, parent=base, base=base)
            cur.execute(sql.SQL("""
                INSERT INTO {} (as_of_date, "tanggalCair", "idGadai") VALUES (%s, %s, 1)
            """).format(qualified(base)), (day, day))

    with patch.dict(os.environ, AS_OF_DATE=day.isoformat()), \
            patch("main.open_source", side_effect=TimeoutError()) as source, \
            patch("retry.sleep", side_effect=fill_date) as wait:
        code = main.main()
    assert code == 0
    source.assert_called_once()
    wait.assert_called_once_with(1)
    assert observer.execute(sql.SQL("""
        SELECT status, retry_count, total_rows FROM {} WHERE as_of_date=%s
    """).format(history), (day,)).fetchall() == [("SKIP", 1, 0)]
    print("PASS tanggal terisi saat jeda | SKIP sebelum membuka ulang sumber")


def run():
    options = read_config("POSTGRES")
    if database_env() != "development" or options["dbname"] != "datamart_dev":
        raise RuntimeError("Gunakan DB_ENV=development dan datamart_dev")
    base = "it_retry_" + uuid4().hex[:12]
    history = qualified("mon_" + base)
    with psycopg.connect(**options) as observer:
        observer.execute(create_statement(load_columns(mapping.OUTPUT), base))
        try:
            with patch.dict(os.environ, APP_ENV="development", AS_OF_DATE=DAY.isoformat(),
                            RETRY_ENABLED="true", MAX_RETRIES="1", RETRY_DELAY="1",
                            DRY_RUN="false", REPLACE_PARTITION="false",
                            BATCH_SIZE=str(SIZE), MYSQL_READ_TIMEOUT="60"), \
                    patch("main.locked_date", partial(locked_date, base=base)), \
                    patch("main.copy_batches", partial(main.copy_batches, base=base)), \
                    patch("monitoring.Monitor", partial(monitoring.Monitor, table="mon_" + base)):
                verify_restart(observer, base, history)
                verify_skip(observer, base, history)
        finally:
            observer.execute(sql.SQL("DROP TABLE IF EXISTS {}, {}").format(qualified(base), history))


if __name__ == "__main__":
    run()
