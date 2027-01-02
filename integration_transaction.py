"""Uji transaksi V4 melalui main dengan sumber sintetis dan tabel development terpisah."""
import os
from contextlib import nullcontext
from datetime import date
from functools import partial
from itertools import islice
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg
from psycopg import sql

import main
import mapping
import monitoring
from config import database_env, read_config
from create_table import SCHEMA, create_statement, load_columns
from partition import day_name, qualified


def run():
    options = read_config("POSTGRES")
    if database_env() != "development" or options["dbname"] != "datamart_dev":
        raise RuntimeError("Gunakan DB_ENV=development dan datamart_dev")
    base = "it_v4_" + uuid4().hex[:12]
    parent = qualified(base)
    history = qualified("mon_" + base)
    checkpoint = qualified("cp_" + base)
    columns = load_columns(mapping.OUTPUT)
    day = date(2000, 1, 2)

    def row(position, key):
        values = {"tanggalCair": position, "as_of_date": position, "idGadai": key, "saldoPokok": key}
        return tuple(values.get(name) for name, _, _ in columns)

    with psycopg.connect(**options) as observer:
        def visible(position):
            return observer.execute(sql.SQL(
                'SELECT "idGadai" FROM {} WHERE as_of_date = %s ORDER BY 1'
            ).format(parent), (position,)).fetchall()

        def attempt(position, keys, status, *, dry=False, replace=False):
            partition = qualified(day_name(position, base)).as_string()
            original = observer.execute("SELECT to_regclass(%s)::oid", (partition,)).fetchone()
            before = visible(position)
            remaining = iter(keys)
            reads = []

            def fetch(size):
                reads.append(visible(position))
                return [row(position, key) for key in islice(remaining, size)]

            source = Mock(fetchmany=fetch)
            with patch.dict(os.environ, AS_OF_DATE=position.isoformat(), DRY_RUN=str(dry).lower(),
                            REPLACE_PARTITION=str(replace).lower()), \
                    patch("main.open_source", return_value=nullcontext(source)):
                code = main.main()
            assert code == (1 if status == "FAILED" else 0)
            batches = 0 if status == "SKIP" else 2
            assert reads == ([] if not batches else [before] * 3)
            assert observer.execute(sql.SQL("""
                SELECT status, dry_run, total_batch, total_rows FROM {} ORDER BY id DESC LIMIT 1
            """).format(history)).fetchone() == (status, dry, batches, len(keys) if batches else 0)
            if status == "SUCCESS" and not dry:
                assert visible(position) == [(key,) for key in keys]
            else:
                assert visible(position) == before
                assert observer.execute("SELECT to_regclass(%s)::oid", (partition,)).fetchone() == original
            assert not observer.execute("""
                SELECT 1 FROM pg_class WHERE relnamespace=%s::regnamespace AND relkind='r'
                AND (starts_with(relname,%s) OR starts_with(relname,%s) AND strpos(relname,'_bak_')>0)
            """, (SCHEMA, "stg_" + base + "_", base + "_")).fetchone()

        observer.execute(create_statement(columns, base))
        try:
            with patch.dict(os.environ, APP_ENV="development", RETRY_ENABLED="false",
                            BATCH_SIZE="2", MYSQL_READ_TIMEOUT="60", SOURCE_SNAPSHOT_VERIFIED="true"), \
                    patch("main.locked_date", partial(main.locked_date, base=base)), \
                    patch("main.copy_batches", partial(main.copy_batches, base=base)), \
                    patch("monitoring.Monitor", partial(monitoring.Monitor, table="mon_" + base)):
                attempt(day, [1, 2, 3], "SUCCESS", dry=True)
                attempt(day, [1, 2, 3], "SUCCESS")
                assert observer.execute("SELECT to_regclass(%s)", (checkpoint.as_string(),)).fetchone() == (None,)
                attempt(day, [1, 2, 3], "SKIP")
                print("PASS dry run, commit tanpa checkpoint, visibilitas dan SKIP")

                # Kunci tabel lama agar pembacaan maupun penulisan checkpoint terdeteksi.
                observer.execute(sql.SQL("CREATE TABLE {} (position date, last_id bigint)").format(checkpoint))
                next_day = date(2000, 1, 3)
                observer.execute(sql.SQL("INSERT INTO {} VALUES (%s, 2)").format(checkpoint), (next_day,))
                with psycopg.connect(**options) as guard, guard.transaction():
                    guard.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE").format(checkpoint))
                    attempt(day, [4, 5, 6], "SUCCESS", dry=True, replace=True)
                    aggregate = monitoring.record_staging

                    def change_balance(cur, target, position):
                        cur.execute(sql.SQL('UPDATE {} SET "saldoPokok" = 0').format(target))
                        return aggregate(cur, target, position)

                    with patch("monitoring.record_staging", change_balance):
                        attempt(day, [4, 5, 6], "FAILED", replace=True)
                    assert observer.execute(sql.SQL(
                        "SELECT error_message FROM {} ORDER BY id DESC LIMIT 1"
                    ).format(history)).fetchone()[0].startswith("SUM saldoPokok")
                    attempt(next_day, [1, 2, 3], "SUCCESS")
                assert observer.execute(sql.SQL("TABLE {}").format(checkpoint)).fetchall() == [(next_day, 2)]
                print("PASS rollback replace, monitoring dan checkpoint lama tetap utuh")
        finally:
            observer.execute(sql.SQL("DROP TABLE IF EXISTS {}, {}, {}").format(parent, history, checkpoint))


if __name__ == "__main__":
    run()
