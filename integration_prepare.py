"""Uji struktur dan rollback di development, dengan nama acak dan tanpa MySQL."""
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

import prepare_tables as app
from config import database_env, read_config
from create_table import load_columns, relation, ValidationError
from partition import qualified


def run():
    if database_env() != "development":
        raise RuntimeError("Jalankan hanya dengan DB_ENV=development")
    options = read_config("POSTGRES")
    cols = load_columns(app.mapping.OUTPUT)
    base = "it_" + uuid4().hex[:16]
    monitor = "mon_" + base
    cp = app.checkpoint_table(base)
    names = [base, monitor, cp]
    with psycopg.connect(**options) as db, db.transaction(force_rollback=True), db.cursor() as cur:
        app.verify_target(cur, options, "development")

        def prepare():
            with db.transaction():
                return app.prepare(cur, cols, apply=True, base=base, monitor=monitor)

        assert all(relation(cur, n) is None for n in names)
        with patch.object(app, "ensure_monitoring", side_effect=RuntimeError("simulasi")):
            try:
                prepare()
            except RuntimeError as error:
                assert str(error) == "simulasi"
            else:
                raise AssertionError("Seharusnya gagal")
        assert all(relation(cur, n) is None for n in names)
        print("PASS rollback setelah tabel pertama")

        with db.transaction(force_rollback=True):
            ids, created = prepare()
            assert created == names
            assert prepare() == (ids, [])
            print("PASS tiga tabel baru dan pengulangan tanpa perubahan")
            for field, _ in app.SOURCE_COLUMNS + app.STAGING_COLUMNS:
                cur.execute(sql.SQL("ALTER TABLE {} DROP COLUMN {}")
                            .format(qualified(monitor), sql.Identifier(field)))
            cur.execute(sql.SQL("""INSERT INTO {} (job_name,as_of_date,dry_run,status,total_rows)
                VALUES ('test',current_date,true,'SUCCESS',7)""").format(qualified(monitor)))
            assert prepare() == (ids, [])
            assert prepare() == (ids, [])
            cur.execute(sql.SQL("""SELECT total_rows,source_count,source_sum_pokok_awal,
                source_sum_saldo_pokok,source_sum_saldo_bunga FROM {}""").format(qualified(monitor)))
            assert cur.fetchall() == [(7, None, None, None, None)]
            for field, _ in app.STAGING_COLUMNS:
                cur.execute(sql.SQL("ALTER TABLE {} DROP COLUMN {}")
                            .format(qualified(monitor), sql.Identifier(field)))
            cur.execute(sql.SQL("UPDATE {} SET source_count=7, source_sum_saldo_pokok=25.5")
                        .format(qualified(monitor)))
            assert prepare() == (ids, [])
            assert prepare() == (ids, [])
            cur.execute(sql.SQL("""SELECT source_count,source_sum_saldo_pokok,staging_count,
                staging_sum_pokok_awal,staging_sum_saldo_pokok,staging_sum_saldo_bunga
                FROM {}""").format(qualified(monitor)))
            assert cur.fetchall() == [(7, 25.5, None, None, None, None)]
            print("PASS migrasi monitoring berulang tanpa mengubah riwayat")

        app.ensure_checkpoint(cur, base)
        cur.execute(sql.SQL("INSERT INTO {} VALUES (current_date,'test',1,1,1,'x','v','RUNNING')")
                    .format(qualified(cp)))
        original = relation(cur, cp)
        with db.transaction(force_rollback=True):
            app.ensure_monitoring(cur, qualified(monitor))
            cur.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN total_rows SET DEFAULT 42")
                        .format(qualified(monitor)))
            try:
                prepare()
            except ValidationError as error:
                assert "default" in str(error)
            else:
                raise AssertionError("Default salah tidak terdeteksi")
            assert relation(cur, base) is None
            print("PASS struktur tidak sesuai ditolak")
        with patch.object(app, "ensure_monitoring", side_effect=RuntimeError("simulasi")):
            try:
                prepare()
            except RuntimeError:
                assert relation(cur, base) is None
            else:
                raise AssertionError("Seharusnya gagal")
        ids, created = prepare()
        assert created == [base, monitor]
        assert prepare() == (ids, [])
        assert relation(cur, cp) == original
        cur.execute(sql.SQL("SELECT stage,total FROM {}").format(qualified(cp)))
        assert cur.fetchall() == [("test", 1)]
        print("PASS sebagian tersedia, objek dan data lama utuh")
    with psycopg.connect(**options) as db, db.cursor() as cur:
        assert all(relation(cur, n) is None for n in names)
    print("PASS objek sintetis sudah bersih")


if __name__ == "__main__":
    run()
