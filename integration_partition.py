"""Simulasi migrasi pada tabel acak, semua objek uji di-rollback."""
from datetime import date
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

import mapping
from config import read_config
from create_table import ValidationError, create_statement, load_columns, relation
from migrate_v1 import migrate, verify
from partition import day_name, ensure_day, qualified


def require(ok, label):
    if not ok:
        raise RuntimeError(label)
    print("PASS", label)


def run():
    columns = load_columns(mapping.OUTPUT)
    base = "test_" + uuid4().hex[:16]
    backup = base + "_v1_backup"
    days = [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 31),
            date(2027, 1, 1), date(2028, 2, 29), date(2028, 3, 1)]
    insert = sql.SQL('INSERT INTO {} ("idGadai", as_of_date, "tanggalCair") VALUES (1, %s, %s)').format(
        qualified(base))
    with psycopg.connect(**read_config("POSTGRES")) as db, db.cursor() as cur:
        with db.transaction(force_rollback=True):
            cur.execute("SET LOCAL DateStyle = 'ISO, YMD'")
            cur.execute(create_statement(columns, base, partitioned=False))
            cur.executemany(insert, [(day, day) for day in days])
            original = relation(cur, base)
            require(not migrate(db, columns, base=base), "Pemeriksaan tanpa perubahan")

            def must_fail(reason):
                try:
                    migrate(db, columns, apply=True, base=base)
                except ValidationError as error:
                    require(reason in str(error), reason)
                else:
                    raise RuntimeError("Migrasi seharusnya gagal")

            with db.transaction(force_rollback=True):
                cur.execute(sql.SQL("CREATE TABLE {} (id integer)").format(qualified(backup)))
                must_fail("Nama sudah digunakan")
            with db.transaction(force_rollback=True):
                cur.execute(sql.SQL("CREATE VIEW {} AS SELECT * FROM {}").format(
                    qualified(base + "_view"), qualified(base)))
                must_fail("dependensi")

            def corrupt(cursor, source, parent, prefix, fields):
                cursor.execute(sql.SQL("UPDATE {} SET produk = 'beda'").format(qualified(parent)))
                verify(cursor, source, parent, prefix, fields)

            with patch("migrate_v1.verify", side_effect=corrupt):
                must_fail("Isi salah satu")
            require(relation(cur, base) == original and not relation(cur, backup)
                    and not relation(cur, base + "_v2_new") and not relation(cur, day_name(days[0], base)),
                    "Rollback setelah perubahan isi, V1 tetap utuh")

            require(migrate(db, columns, apply=True, base=base), "Migrasi enam tanggal")
            require(verify(cur, backup, base, base, columns) == dict.fromkeys(days, 1),
                    "79 kolom, pergantian bulan dan tahun, tahun kabisat, ID sama lintas tanggal")
            require(relation(cur, backup) == original, "Backup memakai tabel asli")
            require(not migrate(db, columns, apply=True, base=base), "Eksekusi ulang aman")
            ensure_day(cur, days[0], parent=base, base=base)
            try:
                with db.transaction():
                    cur.execute(insert, (days[0], days[0]))
            except psycopg.errors.UniqueViolation:
                print("PASS Duplikasi dalam satu tanggal ditolak")
            else:
                raise RuntimeError("Duplikasi diterima")
            verify(cur, backup, base, base, columns)
        require(not relation(cur, base) and not relation(cur, backup), "Objek uji dibersihkan")


if __name__ == "__main__":
    run()
