"""Uji V3 pada objek terisolasi di datamart_dev, tanpa koneksi MySQL."""
from datetime import date, timedelta
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

import mapping
import monitoring
from checkpoint import checkpoint_table, run_batches
from config import database_env, read_config
from create_table import SCHEMA, ValidationError, create_statement, load_columns
from date_control import locked_date
from partition import qualified


def load_day(base, columns, day, count):
    rows = []
    for key in range(1, count + 1):
        values = {"as_of_date": day, "tanggalCair": day, "idGadai": key,
                  "produk": "TEST", "pokokAwal": 100, "saldoPokok": key}
        rows.append(tuple(values.get(name) for name, _, _ in columns))
    with locked_date(day, False, base, session=True) as (conn, check):
        if check.status != "READY":
            raise RuntimeError(f"{day} tidak siap dimuat: {check.status}")
        run_batches(conn, columns, iter([rows[:1], rows[1:]]), day, base=base)


def fail_staging(base, columns, day):
    aggregate = monitoring.record_staging

    def change_balance(cur, target, position):
        cur.execute(sql.SQL('UPDATE {} SET "saldoPokok" = 0').format(target))
        return aggregate(cur, target, position)

    with patch("monitoring.record_staging", change_balance), patch("checkpoint.publish") as publish:
        try:
            load_day(base, columns, day, 3)
        except ValidationError as error:
            if "SUM saldoPokok" not in str(error):
                raise
        else:
            raise AssertionError("Staging dengan selisih saldo harus gagal")
        publish.assert_not_called()


def verify(observer, bronze, silver, expected):
    history = observer.execute(sql.SQL(
        "SELECT as_of_date, count(*) FROM {} GROUP BY as_of_date"
    ).format(bronze)).fetchall()
    if dict(history) != expected:
        raise AssertionError(f"Histori bronze berbeda: {history}")
    latest = max(expected)
    shown, count, missing, extra = observer.execute(sql.SQL("""
        WITH newest AS (
            SELECT * FROM {bronze} WHERE as_of_date = (SELECT MAX(as_of_date) FROM {bronze})
        ), visible AS (SELECT * FROM {silver})
        SELECT MAX(as_of_date), COUNT(*),
            (SELECT COUNT(*) FROM (TABLE newest EXCEPT ALL TABLE visible) AS missing),
            (SELECT COUNT(*) FROM (TABLE visible EXCEPT ALL TABLE newest) AS extra)
        FROM visible
    """).format(bronze=bronze, silver=silver)).fetchone()
    print(f"Silver {shown} | Bronze terbaru {expected[latest]} | Silver {count} | "
          f"Kurang {missing} | Lebih {extra}")
    if (shown, count, missing, extra) != (latest, expected[latest], 0, 0):
        raise AssertionError("Isi silver berbeda dari tanggal terbaru di bronze")


def run():
    options = read_config("POSTGRES")
    if database_env() != "development" or options["dbname"] != "datamart_dev" or SCHEMA != "bronze_promas":
        raise RuntimeError("Gunakan DB_ENV=development, datamart_dev dan bronze_promas")
    columns = load_columns(mapping.OUTPUT)
    base = "it_v3_" + uuid4().hex[:14]
    bronze = qualified(base)
    silver = sql.Identifier("silver_promas", base)
    with psycopg.connect(**options) as observer:
        # Ambil definisi view terpasang dengan nama schema lengkap.
        with observer.transaction():
            observer.execute("SET LOCAL search_path = pg_catalog")
            definition = observer.execute(
                """SELECT pg_get_viewdef('silver_promas."Outstanding"'::regclass)"""
            ).fetchone()[0]
            source = 'bronze_promas."Outstanding"'
            if source not in definition:
                raise RuntimeError("View silver tidak membaca induk bronze")
            last = observer.execute('SELECT MAX(as_of_date) FROM bronze_promas."Outstanding"').fetchone()[0]
            start = last or date(2000, 1, 1)
            a, b, c, d = (start + timedelta(days=i) for i in range(1, 5))
            observer.execute(create_statement(columns, base))
            # PostgreSQL juga memakai nama tabel sebagai awalan kolom di subquery MAX.
            query = definition.replace('"Outstanding"', sql.Identifier(base).as_string(observer))
            observer.execute(sql.SQL("CREATE VIEW {} AS ").format(silver) + sql.SQL(query))
        try:
            history = {}
            for label, day, count in [("B", b, 2), ("C", c, 3), ("D", d, 3), ("A", a, 4)]:
                if day == d:
                    fail_staging(base, columns, day)
                    print(f"{label} {day} FAILED sesuai rencana (SUM saldoPokok)")
                else:
                    load_day(base, columns, day, count)
                    history[day] = count
                    print(f"{label} {day} SUCCESS")
                verify(observer, bronze, silver, history)
        finally:
            with observer.transaction():
                observer.execute(sql.SQL("DROP VIEW {}").format(silver))
                observer.execute(sql.SQL("DROP TABLE {}").format(bronze))
                observer.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(qualified(checkpoint_table(base))))
                stages = observer.execute("""
                    SELECT relname FROM pg_class WHERE relnamespace = %s::regnamespace
                    AND relkind = 'r' AND starts_with(relname, %s)
                """, (SCHEMA, "stg_" + base + "_")).fetchall()
                for (stage,) in stages:
                    observer.execute(sql.SQL("DROP TABLE {}").format(qualified(stage)))
    print("PASS V3 | Empat skenario selesai dan objek uji dihapus")


if __name__ == "__main__":
    run()
