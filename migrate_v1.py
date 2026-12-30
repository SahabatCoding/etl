"""Migrasi V1 dalam satu transaksi. Tanpa --apply hanya periksa kesiapan."""
import argparse
import logging

import psycopg
from psycopg import sql

import mapping
from config import read_config
from create_table import (SCHEMA, TABLE, ValidationError, create_statement,
                          load_columns, parent_oid, relation, validate_table)
from partition import check_partition, day_name, ensure_day, qualified


def counts(cur, table):
    cur.execute(sql.SQL("SELECT as_of_date, count(*) FROM {} GROUP BY 1 ORDER BY 1")
                .format(qualified(table)))
    return dict(cur.fetchall())


def check_source(cur, oid):
    # Dependensi PostgreSQL mengikuti OID lama, bukan nama hasil pertukaran.
    # Hentikan jika ada objek khusus yang perlu dipindahkan secara eksplisit.
    cur.execute("""
        SELECT relowner = current_user::regrole AND has_schema_privilege(relnamespace, 'CREATE'),
               relacl IS NULL AND NOT EXISTS (
                   SELECT FROM pg_attribute WHERE attrelid=c.oid AND attacl IS NOT NULL),
               NOT (relrowsecurity OR relhasrules OR relhastriggers OR relispartition
                    OR relhassubclass OR relpersistence <> 'p'),
               NOT EXISTS (SELECT FROM pg_depend d
                   WHERE d.refclassid='pg_class'::regclass AND d.refobjid=c.oid
                   AND d.deptype <> 'i' AND NOT (
                       d.classid='pg_constraint'::regclass AND EXISTS (
                           SELECT FROM pg_constraint k WHERE k.oid=d.objid
                             AND k.conrelid=c.oid AND k.contype IN ('u','n')))),
               NOT EXISTS (SELECT FROM pg_inherits WHERE inhrelid=c.oid)
        FROM pg_class c WHERE c.oid=%s
    """, (oid,))
    checks = ("pemilik atau izin CREATE", "hak akses khusus", "fitur tabel khusus",
              "dependensi eksternal atau indeks tambahan", "pewarisan tabel")
    problems = [label for label, ok in zip(checks, cur.fetchone()) if not ok]
    if problems:
        raise ValidationError("Migrasi dibatalkan. Periksa " + ", ".join(problems))


def verify(cur, source, parent, base, columns):
    old = relation(cur, source)
    new_id = parent_oid(cur, parent)
    if not old or old[1] != "r" or not new_id:
        raise ValidationError("Tabel sumber atau induk tidak ditemukan")
    validate_table(cur, old[0], columns)
    validate_table(cur, new_id, columns)
    cur.execute("""
        SELECT a.relowner=b.relowner AND a.relacl IS NOT DISTINCT FROM b.relacl
        FROM pg_class a, pg_class b WHERE a.oid=%s AND b.oid=%s
    """, (old[0], new_id))
    if cur.fetchone() != (True,):
        raise ValidationError("Pemilik atau hak akses berbeda")
    expected = counts(cur, source)
    if counts(cur, parent) != expected:
        raise ValidationError("Jumlah baris per tanggal berbeda")
    for day in expected:
        check_partition(cur, new_id, day_name(day, base), day)
    # Kunci unik dan jumlah yang sama memungkinkan perbandingan setiap pasangan.
    cur.execute(sql.SQL("""
        SELECT EXISTS (
            SELECT FROM {} a LEFT JOIN {} b USING (as_of_date, "idGadai")
            WHERE b."idGadai" IS NULL OR ROW(a.*) IS DISTINCT FROM ROW(b.*)
        )
    """).format(qualified(source), qualified(parent)))
    if cur.fetchone() != (False,):
        raise ValidationError("Isi salah satu dari 79 kolom berbeda")
    cur.execute(sql.SQL("""
        SELECT as_of_date, tableoid, count(*) FROM {} GROUP BY 1, 2
    """).format(qualified(parent)))
    placed = cur.fetchall()
    correct = {(day, relation(cur, day_name(day, base))[0], n) for day, n in expected.items()}
    if set(placed) != correct:
        raise ValidationError("Penempatan baris pada partisi salah")
    return expected


def migrate(db, columns, *, apply=False, base=TABLE):
    backup, temp = base + "_v1_backup", base + "_v2_new"
    with db.transaction(), db.cursor() as cur:
        cur.execute("SET LOCAL DateStyle = 'ISO, YMD'")
        cur.execute("SET LOCAL lock_timeout = '5s'")
        source = relation(cur, base)
        if not source or source[1] not in ("r", "p"):
            raise ValidationError("Tabel sumber tidak tersedia atau bukan tabel")
        if source[1] == "p":
            validate_table(cur, parent_oid(cur, base), columns)
            for day in counts(cur, base):
                check_partition(cur, source[0], day_name(day, base), day)
            logging.info("Induk sudah tersedia. Tidak ada data atau partisi yang ditambahkan.")
            return False

        if apply:
            cur.execute(sql.SQL("LOCK TABLE {} IN ACCESS EXCLUSIVE MODE NOWAIT").format(qualified(base)))
            if relation(cur, base) != source:
                raise ValidationError("Sumber berubah setelah pemeriksaan awal")
        validate_table(cur, source[0], columns)
        check_source(cur, source[0])
        historical = counts(cur, base)
        for name in [backup, temp, *(day_name(day, base) for day in historical)]:
            if relation(cur, name):
                raise ValidationError(f"Nama sudah digunakan: {name}")
        for day, count in historical.items():
            logging.info("Sumber %s | %d baris", day, count)
        if not apply:
            logging.info("Pemeriksaan selesai tanpa perubahan.")
            return False

        cur.execute(create_statement(columns, temp))
        for day in historical:
            ensure_day(cur, day, parent=temp, base=base)
        fields = sql.SQL(", ").join(sql.Identifier(name) for name, _, _ in columns)
        cur.execute(sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {}").format(
            qualified(temp), fields, fields, qualified(base)))
        verify(cur, base, temp, base, columns)
        for old, new in [(base, backup), (temp, base)]:
            cur.execute(sql.SQL("ALTER TABLE {} RENAME TO {}").format(qualified(old), sql.Identifier(new)))
        if relation(cur, backup)[0] != source[0] or not parent_oid(cur, base):
            raise ValidationError("Pertukaran nama tidak sesuai")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Migrasikan tabel V1 setelah pemeriksaan")
    args = parser.parse_args()
    try:
        columns = load_columns(mapping.OUTPUT)
        with psycopg.connect(**read_config("POSTGRES")) as db:
            if migrate(db, columns, apply=args.apply):
                logging.info("COMMITTED | Migrasi selesai. Backup V1 dipertahankan.")
        return 0
    except ValueError as exc:
        logging.error("FAILED | %s", exc)
    except psycopg.Error as exc:
        logging.error("FAILED | %s (%s)", type(exc).__name__, exc.sqlstate)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    raise SystemExit(main())
