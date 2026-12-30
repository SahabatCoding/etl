# V1 Tahap 1 — Konfigurasi dan tes koneksi database

**Status awal** — Belum diimplementasikan dan belum diuji.

Pastikan Python bisa menjalankan `SELECT 1` di MySQL produksi dan PostgreSQL `datamart_dev`. Jangan membaca data nasabah atau mengubah tabel.

## Pekerjaan

- [ ] Siapkan `.env.example` berisi host, port, nama database, user dan password untuk kedua koneksi. Isi `POSTGRES_DATABASE=datamart_dev` dan `POSTGRES_SCHEMA=bronze_promas`.
- [ ] Masukkan `.env` dan `.venv/` ke `.gitignore`.
- [ ] Tambahkan `python-dotenv`, `PyMySQL` dan `psycopg[binary]` ke `requirements.txt`.
- [ ] Buat `config.py` untuk membaca dan memvalidasi konfigurasi.
- [ ] Buat `test_connection.py` untuk menguji setiap koneksi secara terpisah. Beri batas waktu koneksi dan tutup setiap koneksi yang terbuka meski tes gagal.

## Cara tes di Windows

Setelah file di atas tersedia, buka PowerShell dan jalankan sekali untuk persiapan awal.

```powershell
Set-Location E:\ETL
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Isi kredensial di `.env` lokal. Gunakan akun MySQL dengan akses baca saja. Untuk setiap pengujian, jalankan perintah berikut dari folder proyek.

```powershell
.\.venv\Scripts\python.exe test_connection.py
```

## Kriteria selesai

- [ ] MySQL dan PostgreSQL masing-masing mengembalikan angka `1` dan menampilkan `SUCCESS`.
- [ ] Jika satu koneksi gagal, hasilnya `FAILED` dan koneksi lain tetap diuji.
- [ ] Semua koneksi ditutup dan password tidak muncul di terminal atau log.

Lanjut ke Tahap 2 setelah semua kriteria terpenuhi.
