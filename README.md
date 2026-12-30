# ETL Outstanding V2 - Tahap 3A

Program Python ini menyalin satu snapshot pinjaman per tanggal dari MySQL ke PostgreSQL `datamart_dev`, tabel `bronze_promas."Outstanding"`. Kunci uniknya adalah pasangan `as_of_date` dan `idGadai`. Program mengunci pasangan tabel dan tanggal selama transaksi. Proses kedua untuk tanggal yang sama berhenti sebelum membuka MySQL. Pemeriksaan mandiri date_control.py melepas kunci saat selesai.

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
| REPLACE_PARTITION | Default `false` melewati tanggal yang berisi data. Gunakan `true` hanya untuk penarikan ulang yang diminta. |
| DRY_RUN | Pakai huruf kecil. `true` untuk rollback, `false` untuk commit setelah validasi. Default jika belum diatur adalah `true`. |
| RETRY_ENABLED | Default `true`. Gunakan `false` untuk menjalankan satu percobaan saja. |
| MAX_RETRIES | Jumlah pengulangan setelah percobaan awal. Default `3`. Nilai `0` mematikan retry. |
| RETRY_DELAY | Jeda awal dalam detik, bilangan bulat positif. Default `30`. |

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

## Migrasi dari V1 ke partisi harian

Untuk instalasi baru, `create_table.py` membuat induk kosong. Untuk tabel biasa V1, gunakan prosedur migrasi berikut setelah mapping tersedia. Hentikan penulis ETL lain dan sediakan ruang untuk salinan data, indeks, dan log transaksi. Jalankan sebagai pemilik tabel pada waktu sepi.

```powershell
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe integration_partition.py
.\.venv\Scripts\python.exe migrate_v1.py
.\.venv\Scripts\python.exe migrate_v1.py --apply
.\.venv\Scripts\python.exe create_table.py
```

Tanpa `--apply`, migrasi hanya memeriksa kesiapan. Jika hak akses khusus, dependensi eksternal, atau konflik nama terdeteksi, hentikan dan tinjau objek terkait. Skrip tidak memindahkan objek khusus secara otomatis. Pengaturan `DRY_RUN` berlaku untuk ETL, bukan perintah migrasi.

Saat diterapkan, migrasi meminta kunci eksklusif tanpa menunggu. Pembacaan dan penulisan lain dapat tertahan selama transaksi. Skrip membuat induk sementara dan satu partisi per tanggal historis, lalu membandingkan jumlah per hari, isi 79 kolom, lokasi fisik baris, dan hak akses. Jika validasi gagal sebelum commit, transaksi dibatalkan. Jika berhasil, tabel asli tetap tersedia sebagai `bronze_promas."Outstanding_v1_backup"`. Backup ini tidak ikut menerima data baru. Menjalankan ulang migrasi pada induk yang sudah ada hanya memeriksa struktur dan partisi berisi data.

## Staging dan partisi otomatis

Untuk tanggal baru, jalankan ETL tanpa membuat partisi manual. Gunakan akun pemilik induk dan partisi dengan izin CREATE di schema tujuan. COPY mengisi staging per batch. Setelah jumlah, tanggal, dan keunikan valid, PostgreSQL memasang staging sebagai partisi harian tanpa menyalin ulang. Program memeriksa jumlah dan lokasi baris lewat induk sebelum commit.

Partisi lama tetap terhubung selama penarikan. Saat pertukaran, pembacaan induk dapat tertahan sebentar. Jika partisi lama kosong, program tetap mengarsipkannya. Nama backup mengikuti pola `Outstanding_YYYYMMDD_bak_<id unik>`. Backup terlepas dari induk dan memerlukan ruang disk. Backup V1 tetap terpisah. Tidak ada penghapusan otomatis. Jika validasi, attach, atau pemeriksaan akhir gagal, rollback mengembalikan keadaan awal.

### Menarik ulang satu tanggal

1. Tentukan tanggal manual dengan `APP_ENV=development` dan `AS_OF_DATE=YYYY-MM-DD`. Simpan pengaturan awal agar bisa dipulihkan. Jangan jalankan jadwal lain dengan konfigurasi replace.
2. Set `REPLACE_PARTITION=true` dan `DRY_RUN=true`. Jalankan `.\.venv\Scripts\python.exe date_control.py`. Pastikan tanggal benar dan status REPLACE. READY berarti akan mengisi tanggal baru atau kosong.
3. Jalankan `.\.venv\Scripts\python.exe main.py`. Dry run juga menguji pertukaran lalu membatalkannya. Pastikan hasil PASSED dan ROLLED BACK. Data lama harus tetap tersedia.
4. Untuk penggantian permanen yang memang diminta, set `DRY_RUN=false` dan jalankan kembali tanpa `--limit`. Periksa COMMITTED, nama backup, dan jumlah baris dari sesi lain.
5. Segera kembalikan `REPLACE_PARTITION=false`, `DRY_RUN=true`, serta mode dan tanggal semula, termasuk jika proses gagal. Jika status UNKNOWN, periksa data sebelum mengulang. Pastikan tidak ada variabel lingkungan proses yang menimpa file.

## Retry otomatis

Jika koneksi terputus, terjadi timeout atau deadlock yang dikenali, program hanya mengulang jika transaksi belum dimulai atau rollback sudah terkonfirmasi. Dengan pengaturan awal, ada maksimal empat percobaan. Jeda sebelum masing-masing retry adalah 30, 60 dan 120 detik.

Program menutup koneksi dan melepas kunci sebelum menunggu. Setiap retry membuka koneksi baru, mengunci tanggal yang sama dan memeriksa statusnya lagi. Jika statusnya SKIP, proses selesai tanpa membuka MySQL. Jika penarikan diperlukan, query dijalankan lagi dari batch pertama. Mode dry run dan batas hasil tetap sama.

Kesalahan konfigurasi, autentikasi, struktur kolom, validasi, duplikasi, interupsi dan gangguan yang tidak dikenali menghentikan proses. Jika rollback gagal atau commit berstatus UNKNOWN, periksa data tujuan sebelum menjalankan ulang.

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe integration_copy.py
.\.venv\Scripts\python.exe integration_staging.py
```

Unit test tidak membuka database. Uji pemetaan lokal dapat dilewati otomatis bila metadata belum tersedia. Uji integrasi memakai PostgreSQL, membuat tabel uji unik dari struktur Outstanding, memeriksa hasil lewat koneksi kedua, lalu menghapus tabel uji.

## Menjalankan ETL

Pilih waktu sepi, gunakan `REPLACE_PARTITION=false`, dan pastikan tanggal berstatus READY. Dengan `DRY_RUN=true`, jalankan satu per satu. Periksa hasil dan rollback sebelum melanjutkan.

```powershell
.\.venv\Scripts\python.exe main.py --limit 1000
.\.venv\Scripts\python.exe main.py --limit 50000
.\.venv\Scripts\python.exe main.py
```

Ketiganya menjalankan query MySQL dan COPY sungguhan. LIMIT membatasi hasil SELECT luar tetapi JOIN dan agregasi masih bisa berat. Mode uji dapat menghasilkan aktivitas disk dan log transaksi PostgreSQL walaupun data dibatalkan.

Untuk menyimpan hasil penuh, pastikan tanggal dan database tujuan benar, set `DRY_RUN=false`, lalu jalankan `.\.venv\Scripts\python.exe main.py` tanpa batas. Program menolak `--limit` dalam mode commit. Query utama dijalankan sekali per percobaan. Satu transaksi mencakup semua batch. Kembalikan mode ke `true` setelah pengujian. Jalankan ulang tanggal yang sama untuk membuktikan SKIP.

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
| REPLACE | Tanggal berisi data dan penggantian diminta. Partisi lama diarsipkan hanya jika commit berhasil. |
| SKIP | Sedikitnya satu baris sudah ada. MySQL tidak dibuka. Periksa kelengkapan secara terpisah jika sebelumnya ada gangguan. |
| PASSED | Jumlah sumber dan tujuan sama serta positif, tanggal sesuai dan tidak ada pelanggaran UNIQUE. Status ini belum membuktikan commit. |
| ROLLED BACK | Perubahan dibatalkan. Ini hasil normal untuk dry run. |
| COMMITTED dan SUCCESS | PostgreSQL mengonfirmasi penyimpanan permanen. |
| FAILED | Periksa mode, konfigurasi, struktur dan tahap gagal. Cari konfirmasi rollback sebelum mencoba lagi. |
| UNKNOWN | Hasil commit belum pasti. Jangan ulang otomatis. Periksa jumlah dan keunikan dari koneksi lain, lalu cocokkan dengan log. |

Kode keluar 0 mencakup SKIP, uji yang lulus dan commit sukses. Kode 1 menandakan gagal, 2 untuk UNKNOWN atau argumen CLI yang ditolak, 130 untuk interupsi sebelum commit. Baca status di log. Validasi teknis belum memverifikasi rumus saldo. Bandingkan nominal dengan laporan bisnis tepercaya untuk tanggal yang sama.

## V2 Tahap 3B - Resume dan checkpoint

Penarikan dengan commit menyimpan staging dan checkpoint dalam satu transaksi per batch. Kunci sesi PostgreSQL menjaga tanggal selama proses aktif. Setelah semua batch valid, attach atau replace dan penghapusan checkpoint dilakukan dalam satu transaksi. Mode `DRY_RUN` tetap memakai alur rollback tanpa checkpoint.

Secara default resume dinonaktifkan. Untuk mengizinkan resume, set `SOURCE_SNAPSHOT_VERIFIED=true` hanya setelah memastikan seluruh tabel sumber mendukung pembacaan snapshot konsisten dalam satu SELECT MySQL. Verifikasi ini memerlukan pemeriksaan engine dan perilaku sumber oleh pengelola database.

Saat resume, program membaca ulang SELECT terurut berdasarkan `idGadai`, menghitung SHA-256 atas prefix yang sudah tersimpan dan mencocokkannya dengan checkpoint serta isi staging. Sisa hasil dibaca dari SELECT yang sama. Ini tetap membaca prefix dari MySQL dan menghemat penulisan ulang ke PostgreSQL. Jika bukti tidak cocok atau snapshot belum terverifikasi, staging lama dibuang dan penarikan dimulai ulang. Status UNKNOWN memerlukan pemeriksaan manual sebelum menjalankan ulang.

## V2 Tahap 4A - Monitoring ETL

Setiap eksekusi membuat riwayat di `bronze_promas.etl_monitoring` melalui koneksi terpisah. Retry memakai ID yang sama. Progres menunjukkan baris dan batch pada percobaan aktif. Saat resume, progres checkpoint dimuat kembali. Mode `dry_run` mencatat hasil pengujian dan tetap membatalkan perubahan data ETL.

Gunakan query berikut dari PostgreSQL untuk melihat proses berjalan.

~~~sql
SELECT id, job_name, as_of_date, total_rows, total_batch, retry_count, status
FROM bronze_promas.etl_monitoring
WHERE status = 'RUNNING'
ORDER BY start_time DESC;
~~~

Untuk melihat riwayat tanggal tertentu, sesuaikan tanggal pada query berikut.

~~~sql
SELECT * FROM bronze_promas.etl_monitoring
WHERE as_of_date = DATE '2026-12-29'
ORDER BY start_time DESC;
~~~

Jika monitoring gagal, program memberi peringatan dan ETL tetap berjalan. Periksa log bila riwayat berhenti pada RUNNING. Status UNKNOWN memerlukan pemeriksaan data tujuan dan checkpoint sebelum menjalankan ulang.
