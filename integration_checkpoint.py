"""Uji checkpoint PostgreSQL dengan tabel acak dan data sintetis."""
from datetime import date
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

import psycopg
from psycopg import sql

import mapping
import monitoring
from load import copy_batches
from checkpoint import checkpoint_table, run_batches, RestartSource
from config import database_env, read_config
from create_table import ValidationError, SCHEMA, create_statement, load_columns
from date_control import locked_date
from partition import qualified
from retry import Retryable


def run():
    if database_env() != "development":
        raise RuntimeError("Gunakan DB_ENV=development")
    columns = load_columns(mapping.OUTPUT)
    names = [c[0] for c in columns]
    base = "it_" + uuid4().hex[:12]
    day = date(2000, 1, 2)

    def row(key, product="TEST"):
        values = {"as_of_date": day, "tanggalCair": day, "idGadai": key, "produk": product}
        values.update(pokokAwal=key, saldoPokok=Decimal("0.15") * key,
                      saldoBunga=Decimal("0.00") if key == 4 else None)
        return tuple(values.get(n) for n in names)

    def interrupted():
        for i in range(1, 4):
            if i == 2:
                with locked_date(day, True, base) as (_, check):
                    assert check.status == "FAILED", "Kunci harus bertahan setelah commit batch"
            yield [row(i)]
        raise TimeoutError()

    def attempt(rows, **options):
        with locked_date(day, True, base, session=True) as (conn, check):
            assert check.status in ("READY", "REPLACE")
            return run_batches(conn, columns, iter(rows), day, base=base,
                               replace=check.status == "REPLACE", **options)

    with psycopg.connect(**read_config("POSTGRES")) as observer:
        observer.execute(create_statement(columns, base))
        table = "mon_" + base
        monitor = monitoring.Monitor(day, True, table=table)
        token = monitoring.active.set(monitor)

        def totals():
            return observer.execute(sql.SQL("""SELECT source_count,source_sum_pokok_awal,
                source_sum_saldo_pokok,source_sum_saldo_bunga,total_rows,total_batch
                FROM {} WHERE id=%s""").format(qualified(table)), (monitor.id,)).fetchone()

        def staging():
            return observer.execute(sql.SQL("""SELECT staging_count,staging_sum_pokok_awal,
                staging_sum_saldo_pokok,staging_sum_saldo_bunga FROM {} WHERE id=%s""")
                .format(qualified(table)), (monitor.id,)).fetchone()

        def dry_batches():
            yield [row(1), row(2)]
            assert staging() == (None,) * 4
            assert totals() == (2, 3, Decimal("0.45"), None, 2, 1)
            yield [row(3)]
            assert totals() == (3, 6, Decimal("0.90"), None, 3, 2)

        try:
            with locked_date(day, False, base) as (conn, check):
                report = copy_batches(conn, columns, dry_batches(), day, base=base)
                assert report.passed and report.transaction == "ROLLED BACK"
            monitor.update(status="SUCCESS")
            assert staging() == (3, 6, Decimal("0.90"), None)
            assert totals() == (3, 6, Decimal("0.90"), None, 3, 2)
            assert observer.execute(sql.SQL("SELECT count(*) FROM {}").format(qualified(base))).fetchone() == (0,)
            assert observer.execute("""SELECT count(*) FROM pg_class WHERE relnamespace=%s::regnamespace
                AND relkind='r' AND (relname=%s OR starts_with(relname,%s) OR starts_with(relname,%s))""",
                (SCHEMA, checkpoint_table(base), "stg_" + base + "_", base + "_")).fetchone() == (0,)
            print("PASS dry run, monitoring tersimpan tanpa data atau checkpoint")
            monitor.close()
            monitor = monitoring.Monitor(day, False, table=table)
            monitoring.active.set(monitor)
            try:
                attempt(interrupted(), allow_resume=True)
            except Retryable:
                pass
            else:
                raise AssertionError("Gangguan harus terjadi")
            cp = qualified(checkpoint_table(base))
            saved = observer.execute(sql.SQL("SELECT stage,batch,total FROM {}").format(cp)).fetchone()
            assert saved[1:] == (3, 3)
            assert staging() == (None,) * 4
            assert totals() == (3, 6, Decimal("0.90"), None, 3, 3)
            # Perubahan pada prefix dengan jumlah dan ID tetap harus terdeteksi.
            changed = [[row(1, "CHANGED")], [row(2)], [row(3)], [row(4)]]
            try:
                attempt(changed, allow_resume=True)
            except RestartSource:
                pass
            else:
                raise AssertionError("Perubahan sumber harus terdeteksi")
            with patch("checkpoint.staging_digest", side_effect=AssertionError("Pembacaan ulang")):
                assert attempt(changed, allow_resume=True, reset=True) == 4
            expected = (4, 10, Decimal("1.50"), 0, 4, 4)
            assert totals() == expected
            assert staging() == expected[:4]
            monitor.start_attempt(1)
            assert staging() == (None,) * 4
            assert observer.execute(sql.SQL("SELECT count(*) FROM {}").format(cp)).fetchone() == (0,)
            try:
                attempt(interrupted(), allow_resume=True)
            except Retryable:
                pass
            assert staging() == (None,) * 4
            monitor.start_attempt(2)
            assert attempt([[row(1)], [row(2)], [row(3)], [row(4)]], allow_resume=True) == 4
            assert totals() == expected
            assert staging() == expected[:4]
            assert attempt([[row(1)], [row(2)], [row(3)], [row(4)]]) == 4
            assert totals() == expected
            result = observer.execute(sql.SQL('SELECT "idGadai" FROM {} ORDER BY 1')
                                      .format(qualified(base))).fetchall()
            assert result == [(1,), (2,), (3,), (4,)]
            print("PASS checkpoint, perubahan sumber, restart dan resume")
            original = monitoring.record_staging

            def change_balance(cur, target, position):
                cur.execute(sql.SQL('UPDATE {} SET "saldoPokok" = "saldoPokok" + 1').format(target))
                return original(cur, target, position)

            with patch("monitoring.record_staging", side_effect=change_balance):
                with locked_date(day, True, base) as (conn, check):
                    report = copy_batches(conn, columns, [[row(5)]], day, replace=True, base=base)
                    assert not report.passed and "saldoPokok" in report.error
                try:
                    attempt([[row(5)]])
                except ValidationError as error:
                    assert "saldoPokok" in str(error)
                else:
                    raise AssertionError("Selisih nominal harus menolak replace")
            assert observer.execute(sql.SQL('SELECT "idGadai" FROM {} ORDER BY 1')
                                    .format(qualified(base))).fetchall() == result
            print("PASS selisih saldo ditolak sebelum replace, partisi lama utuh")
        finally:
            monitoring.active.reset(token)
            monitor.close()
            observer.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(qualified(table)))
            objects = observer.execute("""
                SELECT relname FROM pg_class WHERE relnamespace=%s::regnamespace
                AND relkind='r' AND (starts_with(relname,%s) OR starts_with(relname,%s))
            """, (SCHEMA, base + "_", "stg_" + base + "_")).fetchall()
            observer.execute(sql.SQL("DROP TABLE {} CASCADE").format(qualified(base)))
            observer.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(qualified(checkpoint_table(base))))
            for (name,) in objects:
                observer.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(qualified(name)))


if __name__ == "__main__":
    run()
