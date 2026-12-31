"""Validasi hasil streaming dan COPY untuk satu tanggal posisi."""
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from time import monotonic

import monitoring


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

    def finish(self, cursor, target, totals):
        start = monotonic()
        row = monitoring.record_staging(cursor, target, self.position)
        aggregated = monotonic()
        try:
            self.compare(totals.snapshot(), row)
        finally:
            logging.info("Agregasi dan monitoring %.3f detik | Validasi %.6f detik",
                         aggregated - start, monotonic() - aggregated)

    def compare(self, source, row):
        self.complete = True
        if (not source or len(source) != 4 or type(source[0]) is not int
                or source[0] != self.source):
            self.error = "Total sumber tidak tersedia atau tidak sesuai"
            return
        if (not row or len(row) != 7 or any(type(row[i]) is not int or row[i] < 0
                                           for i in (0, 4, 5, 6))):
            self.error = "Hasil agregasi staging tidak tersedia atau tidak valid"
            return
        self.destination = row[0]
        self.wrong_dates, ids, unique = row[4:]
        self.duplicate = ids != unique
        if not self.source:
            self.error = "Sumber kosong"
        elif self.difference:
            self.error = "Jumlah sumber dan tujuan berbeda"
        elif self.wrong_dates:
            self.error = "Tanggal staging tidak sesuai"
        elif ids != self.destination:
            self.error = "idGadai kosong"
        elif self.duplicate:
            self.error = "Duplikasi idGadai"
        else:
            for i, name in enumerate(("pokokAwal", "saldoPokok", "saldoBunga"), 1):
                left, right = source[i], row[i]
                if left is None and right is None:
                    continue
                if (not isinstance(left, Decimal) or not isinstance(right, Decimal)
                        or not left.is_finite() or not right.is_finite() or left != right):
                    self.error = f"SUM {name} berbeda atau tidak valid"
                    break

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
