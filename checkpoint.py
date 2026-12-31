"""Checkpoint dan staging per batch. Kunci sesi dipegang oleh pemanggil."""
import hashlib
import json
import logging
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from time import monotonic
from uuid import uuid4

import psycopg
import monitoring
from psycopg import sql

from create_table import TABLE, ValidationError
from load import CommitUnknown, commit
from retry import Retryable, transient_reason
from partition import publish, qualified, relation
from staging import create_staging
from validate import Validation


def fingerprint_row(row):
    def encode(value):
        if value is None:
            return ["null"]
        if isinstance(value, (int, float, Decimal)):
            number = Decimal(str(int(value) if isinstance(value, bool) else value))
            return ["number", format(number.normalize(), "f")]
        if isinstance(value, (datetime, date, time)):
            return ["date", value.isoformat()]
        if isinstance(value, (bytes, bytearray, memoryview)):
            return ["bytes", bytes(value).hex()]
        if isinstance(value, str):
            return ["text", value]
        raise ValidationError("Tipe nilai tidak didukung untuk checkpoint")

    data = json.dumps([encode(v) for v in row], ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).digest()


def add_rows(digest, rows):
    for row in rows:
        digest.update(fingerprint_row(row))


def checkpoint_table(base):
    return "cp_" + base


def ensure_checkpoint(cur, base):
    cur.execute(sql.SQL("""
        CREATE TABLE IF NOT EXISTS {} (
            position date PRIMARY KEY, stage text NOT NULL, batch bigint NOT NULL,
            last_id bigint NOT NULL, total bigint NOT NULL, digest text NOT NULL,
            version text NOT NULL, status text NOT NULL
        )
    """).format(qualified(checkpoint_table(base))))


def valid_stage(name, day, base):
    return bool(re.fullmatch(re.escape(f"stg_{base}_{day:%Y%m%d}_") + r"[0-9a-f]{16}", name))


def get_checkpoint(cur, day, base):
    ensure_checkpoint(cur, base)
    cur.execute(sql.SQL("SELECT stage,batch,last_id,total,digest,version,status FROM {} WHERE position=%s")
                .format(qualified(checkpoint_table(base))), (day,))
    return cur.fetchone()


def save_checkpoint(cur, day, base, stage, batch, last_id, total, digest, version, status):
    cur.execute(sql.SQL("""
        INSERT INTO {} (position,stage,batch,last_id,total,digest,version,status)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (position) DO UPDATE SET stage=EXCLUDED.stage,batch=EXCLUDED.batch,
        last_id=EXCLUDED.last_id,total=EXCLUDED.total,digest=EXCLUDED.digest,
        version=EXCLUDED.version,status=EXCLUDED.status
    """).format(qualified(checkpoint_table(base))),
                (day, stage, batch, last_id, total, digest, version, status))


def staging_digest(conn, stage, columns, day):
    names = sql.SQL(",").join(sql.Identifier(c[0]) for c in columns)
    digest = hashlib.sha256()
    count = 0
    last = None
    with conn.cursor(name="verify_" + uuid4().hex) as cur:
        cur.execute(sql.SQL('SELECT {} FROM {} WHERE as_of_date=%s ORDER BY "idGadai"')
                    .format(names, qualified(stage)), (day,))
        index = [c[0] for c in columns].index("idGadai")
        for row in cur:
            add_rows(digest, [row])
            count += 1
            last = row[index]
    return count, last, digest.hexdigest()


def finish_commit(conn, day):
    # CommitUnknown menghentikan retry sampai tujuan diperiksa.
    commit(conn, Validation(day))


def run_batches(conn, columns, rows, day, *, replace=False, base=TABLE, allow_resume=False,
                reset=False):
    """rows adalah iterator batch dari satu SELECT terurut dan konsisten."""
    names = [c[0] for c in columns]
    idx = names.index("idGadai")
    totals = monitoring.SourceTotals(names)
    di = names.index("as_of_date")
    digest = hashlib.sha256()
    stage = None
    batch = total = 0
    last = None
    try:
        with conn.cursor() as cur:
            saved = get_checkpoint(cur, day, base)
            if saved:
                old, n, key, count, expected, version, status = saved
                if not valid_stage(old, day, base):
                    raise ValidationError("Nama staging checkpoint tidak valid")
                exists = relation(cur, old)
                if exists:
                    if exists[1] != "r":
                        raise ValidationError("Staging checkpoint bukan tabel biasa")
                    if not reset and allow_resume and status == "RUNNING" and version == "prefix-sha256-v1":
                        actual = staging_digest(conn, old, columns, day)
                        if actual == (count, key, expected):
                            # Baca prefix dari SELECT yang sama dengan sisa data.
                            for group in rows:
                                take = min(count - total, len(group))
                                add_rows(digest, group[:take])
                                totals.add(group[:take])
                                total += take
                                if total == count:
                                    if digest.hexdigest() == expected:
                                        stage, batch, last = old, n, key
                                        if take < len(group):
                                            rows = prepend(group[take:], rows)
                                        break
                                    break
                    if stage is None and (reset or not allow_resume):
                        cur.execute(sql.SQL("DROP TABLE {}").format(qualified(old)))
                if stage is None:
                    if not reset and allow_resume:
                        raise RestartSource()
                    cur.execute(sql.SQL("DELETE FROM {} WHERE position=%s")
                                .format(qualified(checkpoint_table(base))), (day,))
                    stage = create_staging(cur, day, columns, base)
            else:
                stage = create_staging(cur, day, columns, base)
            if stage is None:
                raise ValidationError("Staging tidak tersedia")
        finish_commit(conn, day)
        monitoring.progress(total, batch, totals)
        start = monotonic()
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
            qualified(stage), sql.SQL(",").join(map(sql.Identifier, names)))
        for group in rows:
            if not group:
                continue
            for row in group:
                if row[di] != day or row[idx] is None or (last is not None and row[idx] <= last):
                    raise ValidationError("Tanggal atau urutan idGadai tidak valid")
                last = row[idx]
            add_rows(digest, group)
            totals.add(group)
            batch += 1
            total += len(group)
            with conn.cursor() as cur:
                with cur.copy(statement) as stream:
                    for row in group:
                        stream.write_row(row)
                save_checkpoint(cur, day, base, stage, batch, last, total, digest.hexdigest(),
                                "prefix-sha256-v1", "RUNNING")
            finish_commit(conn, day)
            monitoring.progress(total, batch, totals)
            logging.info("Checkpoint %s | Batch %d | Total %d", day, batch, total)
            start = monotonic()
        with conn.cursor() as cur:
            target = qualified(stage)
            # Cegah perubahan staging di antara agregasi dan attach.
            cur.execute(sql.SQL("LOCK TABLE {} IN SHARE MODE").format(target))
            report = Validation(day, batch_count=batch, source=total)
            report.finish(cur, target, totals)
            report.log()
            if not report.passed:
                raise ValidationError(report.error)
            publish(cur, stage, day, total, replace=replace, base=base)
            cur.execute(sql.SQL("DELETE FROM {} WHERE position=%s")
                        .format(qualified(checkpoint_table(base))), (day,))
        finish_commit(conn, day)
        logging.info("Finalisasi sampai COMMITTED %.3f detik", monotonic() - start)
        return total
    except BaseException as error:
        if not isinstance(error, CommitUnknown):
            try:
                conn.rollback()
            except Exception:
                raise ValidationError("Rollback tidak terkonfirmasi. Periksa staging dan checkpoint.") from None
            reason = transient_reason(error)
            if reason:
                raise Retryable(f"{reason}, rollback batch berhasil") from None
        raise


class RestartSource(Exception):
    """Buka ulang SELECT dari awal sebelum membuat staging baru."""


def prepend(first, rest):
    yield first
    yield from rest
