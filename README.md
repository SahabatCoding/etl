# ETL Outstanding V1

Program Python ini menyalin satu snapshot pinjaman per tanggal dari MySQL ke PostgreSQL `datamart_dev`, tabel `bronze_promas."Outstanding"`. Kunci uniknya adalah pasangan `as_of_date` dan `idGadai`. Gunakan satu proses per tanggal. Pemeriksaan READY tidak mengunci tanggal untuk proses lain.

## Instalasi

Gunakan Python 3.11 atau lebih baru. Pengujian pengembangan dilakukan di Windows dengan Python 3.14. Dari direktori proyek di PowerShell, jalankan langkah berikut.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Di Linux, buat lingkungan dengan `python3 -m venv .venv`, instal dengan `.venv/bin/python -m pip install -r requirements.txt` dan salin template dengan `cp -n .env.example .env`. Gunakan `.venv/bin/python` untuk menggantikan `.\.venv\Scripts\python.exe` di semua contoh berikut.

## Konfigurasi lokal

Isi host, port, database, pengguna dan password kedua koneksi di `.env`. Gunakan akun baca saja untuk MySQL. PostgreSQL memerlukan akses schema, SELECT dan INSERT serta izin CREATE untuk persiapan tabel dan uji integrasi. Password PostgreSQL boleh kosong jika server mendukungnya. Jangan bagikan `.env`, data nasabah, atau isi folder `metadata/`. Variabel lingkungan proses mengalahkan nilai di file.

| Variabel | Fungsi |
|---|---|
| APP_ENV | `development` memakai AS_OF_DATE. `production` menghitung kemarin menurut TIMEZONE. Mode ini tidak mengganti server database. |
| AS_OF_DATE | Tanggal manual yang valid, misalnya `2026-12-27`. |
| TIMEZONE | Contoh `Asia/Jakarta`. |
| BATCH_SIZE | Jumlah baris sekali baca, biasanya 50000. Bukan batas total hasil. |
| MYSQL_READ_TIMEOUT | Batas waktu tunggu baca MySQL dalam detik, contoh 3600. Sesi ETL juga meminta waktu kirim paling sedikit sebesar nilai ini hingga 3600 detik, tanpa menurunkan nilai server atau mengubah konfigurasi global. |
| DRY_RUN | Pakai huruf kecil. `true` untuk rollback, `false` untuk commit setelah validasi. Default jika belum diatur adalah `true`. |

## Persiapan sebelum penarikan pertama

Pastikan database dan schema sudah tersedia. Jalankan berurutan dan hentikan jika ada langkah gagal.

```powershell
.\.venv\Scripts\python.exe test_connection.py
.\.venv\Scripts\python.exe inspect_schema.py
.\.venv\Scripts\python.exe mapping.py
.\.venv\Scripts\python.exe create_table.py
.\.venv\Scripts\python.exe date_control.py
```

Pemeriksaan metadata dan pemetaan membuat file JSON lokal termasuk `metadata/column_mapping.json` untuk 79 kolom. Ulangi setelah struktur atau query berubah. Pembuatan tabel hanya dilakukan jika belum ada. Tabel lama diperiksa tanpa diubah. Jika hasilnya berbeda, periksa perbedaan sebelum lanjut.

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe integration_copy.py
```

Unit test tidak membuka database. Uji pemetaan lokal dapat dilewati otomatis bila metadata belum tersedia. Uji integrasi memakai PostgreSQL, membuat tabel uji unik dari struktur Outstanding, memeriksa hasil lewat koneksi kedua, lalu menghapus tabel uji.

## Menjalankan ETL

Pilih waktu sepi dan pastikan tanggal berstatus READY. Dengan `DRY_RUN=true`, jalankan satu per satu. Periksa hasil dan rollback sebelum melanjutkan.

```powershell
.\.venv\Scripts\python.exe main.py --limit 1000
.\.venv\Scripts\python.exe main.py --limit 50000
.\.venv\Scripts\python.exe main.py
```

Ketiganya menjalankan query MySQL dan COPY sungguhan. LIMIT membatasi hasil SELECT luar tetapi JOIN dan agregasi masih bisa berat. Mode uji dapat menghasilkan aktivitas disk dan log transaksi PostgreSQL walaupun data dibatalkan.

Untuk menyimpan hasil penuh, pastikan tanggal dan database tujuan benar, set `DRY_RUN=false`, lalu jalankan `.\.venv\Scripts\python.exe main.py` tanpa batas. Program menolak `--limit` dalam mode commit. Query utama dijalankan sekali per penarikan. Satu transaksi mencakup semua batch. Kembalikan mode ke `true` setelah pengujian. Jalankan ulang tanggal yang sama untuk membuktikan SKIP.

Verifikasi dari sesi PostgreSQL lain dengan tanggal yang sesuai. Untuk tanggal yang sebelumnya kosong, hasil sesudah dry run harus nol. Setelah commit, kedua angka harus sama dengan jumlah sumber pada proses commit.

```sql
SELECT COUNT(*) AS jumlah_baris, COUNT(DISTINCT "idGadai") AS kontrak_unik
FROM bronze_promas."Outstanding"
WHERE as_of_date = DATE '2026-12-27';
```

## Membaca hasil

| Status | Arti dan tindakan |
|---|---|
| READY | Belum ada baris pada tanggal tersebut. Penarikan dapat dimulai. |
| SKIP | Sedikitnya satu baris sudah ada. MySQL tidak dibuka. Periksa kelengkapan secara terpisah jika sebelumnya ada gangguan. |
| PASSED | Jumlah sumber dan tujuan sama serta positif, tanggal sesuai dan tidak ada pelanggaran UNIQUE. Status ini belum membuktikan commit. |
| ROLLED BACK | Perubahan dibatalkan. Ini hasil normal untuk dry run. |
| COMMITTED dan SUCCESS | PostgreSQL mengonfirmasi penyimpanan permanen. |
| FAILED | Periksa mode, konfigurasi, struktur dan tahap gagal. Cari konfirmasi rollback sebelum mencoba lagi. |
| UNKNOWN | Hasil commit belum pasti. Jangan ulang otomatis. Periksa jumlah dan keunikan dari koneksi lain, lalu cocokkan dengan log. |

Kode keluar 0 mencakup SKIP, uji yang lulus dan commit sukses. Kode 1 menandakan gagal, 2 untuk UNKNOWN atau argumen CLI yang ditolak, 130 untuk interupsi sebelum commit. Baca status di log. Validasi teknis belum memverifikasi rumus saldo. Bandingkan nominal dengan laporan bisnis tepercaya untuk tanggal yang sama.
