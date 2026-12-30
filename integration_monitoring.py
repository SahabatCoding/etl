"""Uji koneksi monitoring PostgreSQL pada tabel sintetis terpisah."""
from datetime import date
from uuid import uuid4

import psycopg
from psycopg import sql

from config import read_config
from monitoring import Monitor


def run():
    name = "it_monitor_" + uuid4().hex[:12]
    table = sql.Identifier("bronze_promas", name)
    with psycopg.connect(**read_config("POSTGRES")) as observer:
        monitor = Monitor(date(2000, 1, 2), True, table=name)
        try:
            assert monitor.id is not None
            monitor.update(rows=50000, batches=1, retries=1)
            query = sql.SQL("SELECT total_rows,total_batch,retry_count,status FROM {} WHERE id=%s").format(table)
            assert observer.execute(query, (monitor.id,)).fetchone() == (50000, 1, 1, "RUNNING")
            with psycopg.connect(**read_config("POSTGRES")) as etl:
                etl.execute("SELECT 1")
                etl.rollback()
            monitor.update(status="FAILED", message="Simulasi aman")
            assert observer.execute(query, (monitor.id,)).fetchone() == (50000, 1, 1, "FAILED")
            second = Monitor(date(2000, 1, 2), False, table=name)
            try:
                assert second.id != monitor.id
                second.update(status="UNKNOWN", message="Periksa tujuan")
            finally:
                second.close()
            print("PASS monitoring terpisah, progres, rollback dan riwayat")
        finally:
            monitor.close()
            observer.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table))


if __name__ == "__main__":
    run()
