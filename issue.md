# V1 Tahap 2 — Membaca struktur dan tipe data MySQL serta PostgreSQL

Siapkan informasi struktur tabel (metadata) untuk pemetaan tipe data di Tahap 3. Gunakan kembali konfigurasi koneksi dari #1.

## Pekerjaan

- [ ] Buat `inspect_schema.py` menggunakan `config.py`.
- [ ] Di MySQL produksi, periksa semua tabel dan kolom yang dirujuk query outstanding, termasuk JOIN dan subquery. Laporkan jika ada yang hilang atau tidak bisa diakses.
- [ ] Di PostgreSQL, pastikan database `datamart_dev` dan schema `bronze_promas` tersedia. Periksa tabel `"Outstanding"` dengan kapitalisasi yang sama. Jika belum ada, catat statusnya dan lanjutkan. Tabel baru dibuat pada Tahap 4.
- [ ] Untuk setiap tabel yang tersedia, catat nama dan urutan kolom, tipe data, panjang, presisi, skala, apakah boleh NULL, nilai default, primary key dan indeks beserta urutan kolomnya.
- [ ] Simpan hasil di `metadata/mysql_schema.json` dan `metadata/postgres_schema.json`. Tambahkan `metadata/` ke `.gitignore`.

## Batasan

Hanya baca metadata. Jangan jalankan query outstanding utama, baca data nasabah, ubah struktur database, atau lakukan pemetaan tipe data. Jangan tulis kredensial ke log atau JSON.

## Cara uji di Windows

Dari folder proyek, jalankan `.\.venv\Scripts\python.exe inspect_schema.py` dengan konfigurasi Tahap 1.

## Kriteria selesai

- [ ] Semua tabel dan kolom sumber yang dibutuhkan terverifikasi. Jika ada yang gagal diperiksa, tampilkan nama objek dan penyebabnya tanpa menandai proses berhasil.
- [ ] Schema tujuan terverifikasi dan status tabel `"Outstanding"` tercatat. Jika tabel sudah ada, strukturnya ikut tersimpan.
- [ ] Kedua file JSON bisa dibaca, berisi metadata sesuai hasil pemeriksaan, dan diabaikan Git.
- [ ] Semua koneksi ditutup saat proses berhasil maupun gagal.
