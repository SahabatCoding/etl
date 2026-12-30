"""Pemetaan offline khusus query Outstanding. Tidak membuka koneksi database."""
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parent
SQL = ROOT / "sql/outstanding.sql"
SCHEMA = ROOT / "metadata/mysql_schema.json"
OUTPUT = ROOT / "metadata/column_mapping.json"

# Acuan terpisah agar perubahan urutan di SQL tidak lolos tanpa review.
EXPECTED = """
produk kodeOutlet namaOutlet kodeCabang namaCabang kodeWilayah namaWilayah namaArea
noSbg noCif namaCustomer noKtp tempatLahir tanggalLahir jenisKelamin statusPernikahan
pekerjaan sumberDana pekerjaanPasangan alamatKtp rtKtp rwKtp namakelurahan namaKecamatan
namaKabupaten namaProvinsi kodepos alamatDomisili rtDomisili rwDomisili kelurahanDomisili
kecamatanDomisili kabupatenDomisili provinsiDomisili kodePosDomisili noHp namaSektorEkonomi
tanggalCair tglJatuhTempo tglJatuhTempoCicilan angsuranKe ovd tenor rateFlat ltv pokokAwal
saldoPokok bungaPinjaman saldoBunga biayaAdmin bankFunding idJf namaPendana rateJf porsiJf
statusPinjaman totalTaksiran sumBeratBersih avgKarat stle namaTujuanTransaksi statusAplikasi
idAsalJaminan telepon adminPenjualanHutang jumlahBarang namaJaminan karat beratKotor
beratBersih stleBuyback noWhatsApp noEmergency PemilikNoEmergency titipanPokok bungaAngsuran
saldoPokokReal idGadai as_of_date
""".split()


class Field(NamedTuple):
    mysql: str
    nullable: bool


def postgres_type(mysql):
    kind = mysql.lower()
    if re.fullmatch(r"int(\(\d+\))?", kind):
        return "INTEGER"
    if re.fullmatch(r"varchar\([1-9]\d{0,4}\)", kind):
        return kind.upper()
    if kind.startswith("enum(") or kind == "text":
        return "TEXT"
    if kind == "date":
        return "DATE"
    if kind == "double":
        return "NUMERIC"
    raise ValueError(f"Tipe MySQL belum didukung: {mysql}")


def validate_order(names):
    seen = set()
    for name in names:
        if name in seen:
            raise ValueError(f"Nama kolom duplikat: {name}")
        seen.add(name)
    missing = [name for name in EXPECTED if name not in seen]
    if missing:
        raise ValueError("Kolom hilang atau kapitalisasi berubah: " + ", ".join(missing))
    if names != EXPECTED:
        raise ValueError("Urutan atau jumlah kolom berbeda dari kontrak Outstanding")


def infer(node, lookup):
    """Hanya tangani bentuk ekspresi yang sudah ditinjau di outstanding.sql."""
    if isinstance(node, exp.Column):
        return lookup(node)
    if isinstance(node, exp.Literal) and node.is_int:
        return Field("int", False)
    if isinstance(node, exp.If):
        yes = infer(node.args["true"], lookup)
        no = infer(node.args["false"], lookup)
        types = {postgres_type(yes.mysql), postgres_type(no.mysql)}
        if len(types) == 1:
            result = yes.mysql
        elif types == {"INTEGER", "NUMERIC"}:
            result = "double"
        else:
            raise ValueError(f"Cabang IF berbeda tipe: {yes.mysql}, {no.mysql}")
        return Field(result, yes.nullable or no.nullable)
    if isinstance(node, exp.Replace):
        return Field("text", infer(node.this, lookup).nullable)
    if isinstance(node, exp.DateDiff):
        return Field("int", True)
    if isinstance(node, (exp.Round, exp.Sum)):
        # SUM tanpa nilai dan pembagian dengan nol dapat menghasilkan NULL.
        operands = [lookup(c) for c in node.find_all(exp.Column)]
        if not any(f.mysql.lower() == "double" for f in operands):
            raise ValueError("Tinjau ulang tipe ROUND/SUM, sumber DOUBLE berubah")
        return Field("double", True)
    if node.sql(dialect="mysql") == "CAST(@tanggalNext AS DATE)":
        return Field("date", False)
    raise ValueError(f"Ekspresi belum didukung: {node.sql(dialect='mysql')}")


def resolve_select(query, tables):
    sources = {}
    joins = [(query.args["from_"].this, False)]
    joins.extend((j.this, j.side == "LEFT") for j in query.args.get("joins", []))
    for source, left in joins:
        if isinstance(source, exp.Subquery):
            fields = resolve_select(source.this, tables)
        else:
            if source.name not in tables:
                raise ValueError(f"Tabel hilang: {source.name}")
            fields = {
                c["column_name"]: Field(c["data_type"], c["is_nullable"] == "YES")
                for c in tables[source.name]["columns"]
            }
        sources[source.alias_or_name] = {
            name.lower(): Field(field.mysql, left or field.nullable)
            for name, field in fields.items()
        }

    def lookup(column):
        candidates = [fields[column.name.lower()] for alias, fields in sources.items()
                      if (not column.table or alias == column.table) and column.name.lower() in fields]
        if len(candidates) != 1:
            raise ValueError(f"Kolom sumber hilang atau ambigu: {column.sql()}")
        return candidates[0]

    # Periksa juga kolom dalam JOIN, WHERE dan GROUP BY pada lingkup ini.
    for column in query.find_all(exp.Column):
        if column.find_ancestor(exp.Select) is query:
            lookup(column)
    result = {}
    for item in query.expressions:
        name = item.alias_or_name
        try:
            field = infer(item.unalias(), lookup)
            postgres_type(field.mysql)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from error
        result[name] = field
    return result


def build_mapping(sql, schema):
    if schema.get("success") is not True:
        raise ValueError("Metadata MySQL belum lolos pemeriksaan Tahap 2")
    statements = sqlglot.parse(sql, read="mysql")
    if len(statements) != 2 or not isinstance(statements[0], exp.Set) or not isinstance(statements[1], exp.Select):
        raise ValueError("Query harus berisi SET tanggal posisi dan satu SELECT")
    query = statements[1]
    validate_order([item.alias_or_name for item in query.expressions])
    expressions = [item.unalias().sql(dialect="mysql", comments=False) for item in query.expressions]
    if expressions[-2:] != ["trans_payctrl.idGadai", "CAST(@tanggalNext AS DATE)"]:
        raise ValueError("Sumber idGadai atau as_of_date tidak sesuai")
    fields = resolve_select(query, schema["tables"])
    columns = []
    for position, item in enumerate(query.expressions, 1):
        name = item.alias_or_name
        field = fields[name]
        kind = "expression"
        if isinstance(item.unalias(), exp.Column):
            kind = "alias" if item.alias else "direct"
        columns.append({
            "ordinal_position": position, "column_name": name, "kind": kind,
            "expression": expressions[position - 1], "mysql_type": field.mysql,
            "postgres_type": postgres_type(field.mysql), "nullable": field.nullable,
        })
    return {
        "notes": [
            "Tipe ekspresi disimpulkan secara lokal dari query dan metadata, bukan diukur di server.",
            "NUMERIC tanpa presisi dan skala tetap menghindari pembulatan tambahan saat penyimpanan. "
            "Presisi yang sudah hilang pada DOUBLE tidak dapat dipulihkan. ROUND di SQL tetap berlaku.",
            "as_of_date memerlukan tanggal posisi valid. Kolom LEFT JOIN dapat bernilai NULL.",
        ],
        "columns": columns,
    }


def main():
    try:
        report = build_mapping(SQL.read_text(encoding="utf8"), json.loads(SCHEMA.read_text(encoding="utf8")))
        temp = OUTPUT.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
        if json.loads(temp.read_text(encoding="utf8")) != report:
            raise ValueError("Isi JSON tidak sesuai hasil pemetaan")
        temp.replace(OUTPUT)
    except (OSError, ValueError, KeyError, TypeError, sqlglot.errors.SqlglotError) as error:
        print(f"FAILED - {error}. Jangan gunakan hasil pemetaan lama.", file=sys.stderr)
        return 1
    print(f"SUCCESS - {len(report['columns'])} kolom di {OUTPUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
