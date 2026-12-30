"""Staging berupa tabel PostgreSQL biasa agar dapat di-attach tanpa salin ulang."""
from datetime import timedelta
from uuid import uuid4

from psycopg import sql

from create_table import TABLE, ValidationError, create_statement, parent_oid, relation, validate_table
from partition import qualified


def create_staging(cursor, day, columns, base=TABLE):
    parent = parent_oid(cursor, base)
    if parent is None:
        raise ValidationError("Tabel induk belum tersedia")
    validate_table(cursor, parent, columns)
    name = f"stg_{base}_{day:%Y%m%d}_{uuid4().hex[:16]}"
    cursor.execute(create_statement(columns, name, partitioned=False))
    cursor.execute(sql.SQL("""
        ALTER TABLE {} ADD CHECK (as_of_date >= {} AND as_of_date < {})
    """).format(qualified(name), sql.Literal(day),
                sql.Literal(day + timedelta(days=1))))
    validate_table(cursor, relation(cursor, name)[0], columns)
    return name
