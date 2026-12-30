"""Validasi hasil streaming dan COPY untuk satu tanggal posisi."""
import logging
from dataclasses import dataclass
from datetime import date

from psycopg import sql


@dataclass
class Validation:
    position: date
    batch_count: int = 0
    source: int = 0
    destination: int | None = None
    wrong_dates: int = 0
    duplicate: bool | None = None
    complete: bool = False
    error: str = ""
    transaction: str = "PENDING"

    def read_batch(self, rows, date_index):
        self.batch_count += 1
        self.source += len(rows)
        self.wrong_dates += sum(row[date_index] != self.position for row in rows)
        if self.wrong_dates:
            self.error = "Tanggal posisi tidak sesuai"

    def finish(self, cursor, target):
        # UNIQUE dari Tahap 4 sudah menolak duplikat di dalam dan antarbatch.
        self.complete = True
        self.duplicate = False
        query = sql.SQL("SELECT COUNT(*) FROM {} WHERE as_of_date = %s").format(target)
        cursor.execute(query, (self.position,))
        row = cursor.fetchone()
        if not row or type(row[0]) is not int or row[0] < 0:
            self.error = "Hasil COUNT PostgreSQL tidak valid"
            return
        self.destination = row[0]
        if not self.source:
            self.error = "Sumber kosong"
        elif self.difference:
            self.error = "Jumlah sumber dan tujuan berbeda"

    @property
    def difference(self):
        if self.destination is not None:
            return self.source - self.destination
        return None

    @property
    def passed(self):
        return (self.complete and not self.error and self.source > 0
                and self.difference == 0 and not self.wrong_dates and self.duplicate is False)

    def log(self):
        unknown = "N/A"
        duplicate = {True: "terdeteksi", False: "tidak ada", None: unknown}
        logging.log(
            logging.INFO if self.passed else logging.ERROR,
            "%s | Posisi %s | Batch dibaca %d | Sumber %s | Tujuan %s | "
            "Selisih %s | Duplikasi %s | Tanggal salah %s | %s",
            "PASSED" if self.passed else "FAILED", self.position, self.batch_count,
            self.source if self.complete else f"N/A ({self.source} terbaca)",
            self.destination if self.destination is not None else unknown,
            self.difference if self.difference is not None else unknown,
            duplicate[self.duplicate],
            self.wrong_dates if self.complete or self.wrong_dates else unknown,
            self.error or "Validasi selesai",
        )
