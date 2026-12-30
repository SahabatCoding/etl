# V1 Tahap 3 — Review query dan pemetaan tipe data MySQL ke PostgreSQL

Gunakan metadata dari #2 untuk menentukan tipe PostgreSQL setiap kolom hasil query Outstanding. Hasilnya akan dipakai saat membuat tabel pada Tahap 4 dan menjalankan COPY pada Tahap 6.

## Pekerjaan

- [ ] Simpan query MySQL asli di `sql/outstanding.sql`. Pertahankan logika bisnis, nama, kapitalisasi, dan urutan kolom asli.
- [ ] Tambahkan `idGadai` dari `trans_payctrl` dan `as_of_date` bertipe `DATE` sesuai tanggal posisi query.
- [ ] Buat `mapping.py` untuk membaca query dan `metadata/mysql_schema.json`. Bedakan kolom langsung, kolom dengan alias, dan hasil perhitungan seperti `IF`, `SUM`, `ROUND`, `DATEDIFF`, serta `REPLACE`.
- [ ] Tinjau penggunaan `NUMERIC` untuk nominal uang dari `DOUBLE`. Catat alasan pemilihan presisi dan jumlah angka desimal agar tidak terjadi pembulatan tanpa sengaja.
- [ ] Simpan urutan, nama hasil SELECT, sumber atau ekspresi, tipe MySQL, tipe PostgreSQL, dan apakah nilai boleh NULL di `metadata/column_mapping.json`. Perhatikan kolom dari LEFT JOIN.
- [ ] Buat `test_mapping.py` untuk menguji hasil pemetaan dan kondisi gagal.

## Batasan

Gunakan file lokal. Jangan menjalankan query transaksi, mengoptimasi query, membuat tabel, atau melakukan COPY. Hasil metadata tetap diabaikan Git.

## Cara uji di Windows

Dari folder proyek, jalankan `.\.venv\Scripts\python.exe mapping.py`, lalu `.\.venv\Scripts\python.exe -m unittest test_mapping`.

## Kriteria selesai

- [ ] Setiap kolom hasil SELECT memiliki tepat satu pemetaan. Nama, kapitalisasi, dan urutannya sesuai query.
- [ ] `idGadai` dan `as_of_date` masing-masing muncul sekali. Semua tipe tujuan valid untuk PostgreSQL.
- [ ] Jika ada kolom hilang, nama duplikat, tipe belum diketahui, atau urutan berbeda, proses gagal dengan pesan yang menjelaskan masalahnya.
- [ ] File JSON dapat dibaca kembali dan seluruh pengujian lulus.
