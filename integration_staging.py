"""Uji PostgreSQL lintas koneksi memakai induk khusus dan data sintetis."""
import logging
from datetime import date
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

import mapping
from config import read_config
from create_table import SCHEMA, create_statement, load_columns
from date_control import locked_date
from load import copy_batches
from partition import day_name, ensure_day, qualified
from retry import Retryable, run_with_retry


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def run():
    columns = load_columns(mapping.OUTPUT)
    base = "it_" + uuid4().hex[:14]
    day = date(2000, 1, 2)
    other = date(2000, 1, 1)
    active = day_name(day, base)
    prefix = active + "_bak_"

    def row(key):
        values = {"tanggalCair": day, "as_of_date": day, "idGadai": key, "produk": "TEST"}
        return tuple(values.get(name) for name, _, _ in columns)

    with psycopg.connect(**read_config("POSTGRES")) as observer:
        def related(prefix):
            return [r[0] for r in observer.execute("""
                SELECT relname FROM pg_class WHERE relnamespace=%s::regnamespace
                AND relkind='r' AND starts_with(relname, %s)
            """, (SCHEMA, prefix)).fetchall()]

        def verify(keys, backups, present=True):
            # Selalu baca dari koneksi kedua setelah transaksi ETL berakhir.
            actual = observer.execute(sql.SQL(
                'SELECT as_of_date, "idGadai" FROM {} ORDER BY 1, 2'
            ).format(qualified(base))).fetchall()
            require(actual == [(other, 99)] + [(day, k) for k in keys], "Isi induk berubah")
            children = observer.execute("""
                SELECT c.relname FROM pg_inherits i JOIN pg_class c ON i.inhrelid=c.oid
                WHERE i.inhparent=%s::regclass ORDER BY 1
            """, (qualified(base).as_string(),)).fetchall()
            expected = [(day_name(other, base),)] + ([(active,)] if present else [])
            require(children == expected, "Partisi ganda atau salah nama")
            saved = []
            for name in related(prefix):
                rows = observer.execute(sql.SQL('SELECT "idGadai" FROM {} ORDER BY 1')
                                        .format(qualified(name))).fetchall()
                saved.append([r[0] for r in rows])
            require(sorted(saved) == sorted(backups), "Backup tidak sesuai")
            require(not related("stg_" + base + "_"), "Ada staging tertinggal")

        def process(keys, mode, *, dry=False, replace=False, success=True):
            with locked_date(day, replace, base) as (connection, check):
                require(check.status == mode, "Status tidak sesuai")
                if mode == "SKIP":
                    return
                batches = [[row(k)] for k in keys]
                result = copy_batches(connection, columns, batches, day, dry_run=dry,
                                      replace=check.status == "REPLACE", base=base)
                require(result.passed == success, "Status validasi tidak sesuai")
                expected = "COMMITTED" if success and not dry else "ROLLED BACK"
                require(result.transaction == expected, "Status transaksi tidak sesuai")

        observer.execute(create_statement(columns, base))
        try:
            with observer.transaction(), observer.cursor() as cur:
                ensure_day(cur, other, parent=base, base=base)
                cur.execute(sql.SQL(
                    'INSERT INTO {} (as_of_date, "tanggalCair", "idGadai") VALUES (%s, %s, 99)'
                ).format(qualified(base)), (other, other))
            with locked_date(day, False, base) as (_, first):
                with locked_date(day, True, base) as (_, second):
                    require(first.status == "READY" and second.status == "FAILED", "Konflik kunci")
            print("PASS penguncian tanggal")
            process([1], "READY", dry=True)
            verify([], [], present=False)
            process([1, 2], "READY", replace=True)
            verify([1, 2], [])
            process([], "SKIP")
            verify([1, 2], [])
            print("PASS dry run, ATTACH dan SKIP")
            process([3], "REPLACE", replace=True, dry=True)
            verify([1, 2], [])
            print("Uji negatif: duplikasi dan gangguan setelah DETACH harus menghasilkan FAILED")
            process([3, 3], "REPLACE", replace=True, success=False)
            verify([1, 2], [])
            with patch("partition.attach", side_effect=RuntimeError("simulasi setelah DETACH")) as fault:
                process([3], "REPLACE", replace=True, success=False)
                fault.assert_called_once()
            verify([1, 2], [])
            print("PASS rollback replace, duplikasi, dan kegagalan setelah DETACH")
            with patch("partition.attach", side_effect=psycopg.errors.DeadlockDetected()), \
                    patch("retry.sleep") as wait:
                try:
                    run_with_retry(day, lambda: process([3], "REPLACE", replace=True), 1, 30)
                except Retryable:
                    wait.assert_called_once_with(30)
                else:
                    raise RuntimeError("Deadlock terus-menerus harus gagal")
            verify([1, 2], [])
            print("PASS batas retry setelah DETACH, partisi lama utuh")

            attempts = []
            connections = []
            key_index = [c[0] for c in columns].index("idGadai")
            original_write = psycopg.Copy.write_row

            def write(stream, record):
                original_write(stream, record)
                attempts[-1].append(record[key_index])
                if attempts == [[3, 6]]:
                    raise TimeoutError("Simulasi gangguan di tengah batch kedua")

            def attempt():
                with locked_date(day, True, base) as (conn, check):
                    require(check.status == "REPLACE", "Gagal mengunci ulang")
                    connections.append(conn)
                    attempts.append([])
                    return copy_batches(conn, columns, [[row(3)], [row(6), row(7)]],
                                        day, dry_run=False, replace=True, base=base)

            def pause(seconds):
                require(seconds == 30 and connections[-1].closed, "Koneksi belum ditutup")
                verify([1, 2], [])
                with locked_date(day, True, base) as (_, check):
                    require(check.status == "REPLACE", "Kunci belum dilepas")

            with patch("retry.sleep", side_effect=pause) as wait, \
                    patch.object(psycopg.Copy, "write_row", write):
                result = run_with_retry(day, attempt, 1, 30)
                wait.assert_called_once_with(30)
            require(result.transaction == "COMMITTED" and attempts == [[3, 6], [3, 6, 7]],
                    "Retry tidak dimulai dari batch pertama")
            verify([3, 6, 7], [[1, 2]])
            print("PASS retry dari batch pertama tanpa duplikasi atau staging tersisa")
            process([4, 5], "REPLACE", replace=True)
            verify([4, 5], [[1, 2], [3, 6, 7]])
            print("PASS REPLACE berulang dan backup unik")
            empty_day = date(2000, 1, 3)
            with observer.transaction(), observer.cursor() as cur:
                empty = ensure_day(cur, empty_day, parent=base, base=base)
            with locked_date(empty_day, False, base) as (connection, check):
                require(check.status == "READY", "Partisi kosong seharusnya READY")
                values = {"idGadai": 5, "as_of_date": empty_day, "tanggalCair": empty_day}
                rows = [tuple(values.get(c[0]) for c in columns)]
                result = copy_batches(connection, columns, [rows], empty_day, dry_run=False, base=base)
                require(result.transaction == "COMMITTED", "Partisi kosong gagal diganti")
            require(observer.execute(sql.SQL("SELECT count(*) FROM {} WHERE as_of_date=%s")
                                     .format(qualified(base)), (empty_day,)).fetchone() == (1,),
                    "Isi partisi kosong salah")
            require(len(related(empty + "_bak_")) == 1, "Backup kosong tidak ada")
            require(not related("stg_" + base + "_"), "Staging tertinggal")
            print("PASS partisi kosong dan pembersihan staging")
        finally:
            # Hanya objek dengan awalan acak milik satu eksekusi tes ini.
            observer.execute(sql.SQL("DROP TABLE {}").format(qualified(base)))
            for name in related(base + "_") + related("stg_" + base + "_"):
                observer.execute(sql.SQL("DROP TABLE {}").format(qualified(name)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    run()
