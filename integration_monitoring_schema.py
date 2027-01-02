"""Uji schema monitoring di datamart_dev. --apply memasang struktur setelah uji lulus."""
import argparse
from pathlib import Path

import psycopg

from config import database_env, read_config


DDL = Path(__file__).parent / "sql" / "etl_monitoring.sql"
COMMON = {
    "start_time": "timestamptz", "end_time": "timestamptz", "duration_seconds": "numeric",
    "ram_start_mb": "numeric", "ram_end_mb": "numeric", "ram_peak_mb": "numeric",
    "source_count": "int8", "destination_count": "int8",
    "source_sum_pokok_awal": "numeric", "destination_sum_pokok_awal": "numeric",
    "source_sum_saldo_pokok": "numeric", "destination_sum_saldo_pokok": "numeric",
    "source_sum_saldo_bunga": "numeric", "destination_sum_saldo_bunga": "numeric",
    "status": "text", "error_message": "text",
}
COLUMNS = {
    "job_run": {
        "run_id": "int8", "job_name": "text", "as_of_date": "date",
        "dry_run": "bool", "total_batch": "int4", "retry_count": "int4",
    },
    "batch_run": {
        "batch_id": "int8", "run_id": "int8", "attempt_no": "int4",
        "batch_no": "int4", "first_id": "int8", "last_id": "int8",
    },
}


def verify_structure(db):
    for table, specific in COLUMNS.items():
        columns = db.execute("""
            SELECT column_name, udt_name, is_identity FROM information_schema.columns
            WHERE table_schema='etl_monitoring' AND table_name=%s
        """, (table,)).fetchall()
        if {name: kind for name, kind, _ in columns} != (specific | COMMON):
            raise AssertionError(f"{table} harus memiliki 22 kolom sesuai desain V4")
        primary = "run_id" if table == "job_run" else "batch_id"
        identities = [name for name, _, identity in columns if identity == "YES"]
        keys = db.execute("""
            SELECT pg_get_constraintdef(oid) FROM pg_constraint
            WHERE conrelid=%s::regclass AND contype IN ('p', 'f', 'u') AND convalidated
        """, ("etl_monitoring." + table,)).fetchall()
        required = {f"PRIMARY KEY ({primary})"}
        if table == "batch_run":
            required.update({
                "FOREIGN KEY (run_id) REFERENCES etl_monitoring.job_run(run_id)",
                "UNIQUE (run_id, attempt_no, batch_no)",
            })
        if identities != [primary] or not required.issubset({row[0] for row in keys}):
            raise AssertionError(f"Periksa identity dan constraint {table}")

    index = db.execute("""
        SELECT 1 FROM pg_index i JOIN pg_attribute a
          ON a.attrelid=i.indrelid AND a.attnum=i.indkey[0]
        WHERE i.indrelid='etl_monitoring.job_run'::regclass AND a.attname='as_of_date'
          AND i.indisvalid AND i.indpred IS NULL
    """).fetchone()
    if not index:
        raise AssertionError("Indeks job_run.as_of_date tidak tersedia")


def verify_inserts(db):
    job = db.execute("""
        INSERT INTO etl_monitoring.job_run (job_name, as_of_date, dry_run, status, source_count)
        VALUES ('TEST', DATE '2000-01-02', true, 'RUNNING', 0)
        RETURNING run_id, source_count, destination_count, ram_peak_mb
    """).fetchone()
    run_id = job[0]
    if run_id is None or job[1:] != (0, None, None):
        raise AssertionError("Periksa ID otomatis, nol dan NULL pada job")

    def insert_batch(job_id, attempt, batch):
        return db.execute("""
            INSERT INTO etl_monitoring.batch_run
                (run_id, attempt_no, batch_no, status, source_sum_saldo_bunga)
            VALUES (%s, %s, %s, 'RUNNING', 0)
            RETURNING batch_id, source_sum_saldo_bunga, destination_sum_saldo_bunga, end_time
        """, (job_id, attempt, batch)).fetchone()

    first = insert_batch(run_id, 1, 1)
    second = insert_batch(run_id, 2, 1)
    if first[0] is None or first[0] == second[0] or first[1:] != (0, None, None):
        raise AssertionError("Periksa ID otomatis, nol dan NULL pada batch")

    invalid = [
        ((run_id, 1, 1), psycopg.errors.UniqueViolation),
        ((None, 1, 1), psycopg.errors.NotNullViolation),
        ((run_id, None, 1), psycopg.errors.NotNullViolation),
        ((run_id, 1, None), psycopg.errors.NotNullViolation),
        ((-1, 1, 1), psycopg.errors.ForeignKeyViolation),
    ]
    for values, expected_error in invalid:
        try:
            # Setiap penolakan hanya membatalkan satu savepoint.
            with db.transaction():
                insert_batch(*values)
        except expected_error:
            continue
        raise AssertionError(f"PostgreSQL seharusnya menolak batch dengan {expected_error.__name__}")


def run(apply=False):
    options = read_config("POSTGRES")
    if database_env() != "development" or options["dbname"] != "datamart_dev":
        raise RuntimeError("Gunakan DB_ENV=development dan datamart_dev")
    ddl = DDL.read_text(encoding="utf8")
    with psycopg.connect(**options) as db:
        db.execute("SET search_path = pg_catalog")
        db.execute("SET lock_timeout = '5s'")
        with db.transaction(force_rollback=True):
            db.execute(ddl)
            verify_structure(db)
            verify_inserts(db)
        print("PASS struktur, ID otomatis, relasi, keunikan, NULL dan nol | Uji di-rollback")
        if apply:
            with db.transaction():
                db.execute(ddl)
                verify_structure(db)
            print("PASS schema etl_monitoring di-commit di datamart_dev")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Simpan schema setelah pengujian")
    run(parser.parse_args().apply)
