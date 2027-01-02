# ETL Outstanding V2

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
| DB_ENV | Memilih koneksi PostgreSQL untuk persiapan tabel. Gunakan `development` untuk `POSTGRES_DEV_*` atau `production` untuk `POSTGRES_PROD_*`. |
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

## Pindah laptop Windows atau menyiapkan PostgreSQL lokal

Kalau `Outstanding` sudah ada tetapi `etl_monitoring` atau `cp_Outstanding` belum ada, ikuti langkah yang sama. Perintah di langkah 3 membuat tabel yang kurang tanpa menarik data pinjaman. Riwayat dan checkpoint dari laptop lama tidak ikut pindah.

### 1. Siapkan laptop dan database

Clone repo di laptop baru, buka PowerShell di folder proyek dan ikuti bagian **Instalasi**. Buat ulang `.venv` dan isi `.env` dari template. Git tidak membawa `.env`, `.venv` atau folder `metadata`.

Pastikan PostgreSQL lokal berjalan. Jika database belum ada, jalankan perintah berikut **sekali** di DBeaver pada koneksi PostgreSQL lokal, dengan auto-commit aktif.

```sql
CREATE DATABASE datamart_dev;
```

Buka koneksi ke `datamart_dev` memakai akun lokal yang akan dipakai ETL. Jalankan perintah berikut jika schema belum ada.

```sql
CREATE SCHEMA IF NOT EXISTS bronze_promas;
```

### 2. Arahkan ETL ke laptop baru

Sesuaikan bagian berikut di `.env`. Ganti `postgres` dengan nama akun lokal jika berbeda. Isi password sesuai server lokal. Biarkan kosong hanya jika koneksi tanpa password diizinkan.

```dotenv
DB_ENV=development
APP_ENV=development
POSTGRES_DEV_HOST=127.0.0.1
POSTGRES_DEV_PORT=5432
POSTGRES_DEV_DATABASE=datamart_dev
POSTGRES_DEV_SCHEMA=bronze_promas
POSTGRES_DEV_USER=postgres
POSTGRES_DEV_PASSWORD=
DRY_RUN=true
REPLACE_PARTITION=false
```

Buka PowerShell baru di folder proyek. Periksa koneksi dan tabel yang sudah ada.

```powershell
.\.venv\Scripts\python.exe check_postgres.py
```

Pastikan hasilnya menunjukkan `development`, `datamart_dev`, `bronze_promas`, `USAGE=True` dan `CREATE=True`. Pesan `Tabel terdeteksi: belum ada` wajar untuk database baru.

Jika `metadata/column_mapping.json` belum ada atau query berubah, isi konfigurasi `MYSQL_*` di `.env` dengan akun baca saja. Jalankan kedua perintah berikut satu per satu. Berhenti jika muncul kesalahan. Langkah ini membaca struktur sumber dan membuat pemetaan 79 kolom. Jika pemetaan yang sesuai sudah tersedia, langsung ke langkah 3.

```powershell
.\.venv\Scripts\python.exe inspect_schema.py
.\.venv\Scripts\python.exe mapping.py
```

### 3. Periksa dan buat tiga tabel lokal

Simpan `DB_ENV=development` di `.env`. Jalankan perintah ini dari folder proyek untuk memeriksa tabel tanpa mengubah database.

```powershell
.\.venv\Scripts\python.exe prepare_tables.py
```

Baca baris pertama. Pastikan profilnya `development`, host lokal, port sesuai, database `datamart_dev` dan schema `bronze_promas`. Jika berbeda, berhenti. Periksa `.env` dan buka terminal baru karena nilai yang pernah diatur lewat `$env:DB_ENV` di PowerShell mengalahkan isi file.

Jika muncul `FAILED | Belum tersedia` beserta nama tabel, jalankan perintah berikut untuk membuat tabel yang kurang. Jika muncul kesalahan koneksi, hak akses atau struktur, periksa penyebabnya terlebih dahulu.

```powershell
.\.venv\Scripts\python.exe prepare_tables.py --apply
```

Di development, perintah ini langsung berjalan tanpa konfirmasi. Perubahan struktur tetap tersimpan meskipun `DRY_RUN=true`. Tunggu pesan `SUCCESS | Verifikasi koneksi kedua selesai`.

### 4. Verifikasi dari koneksi baru

```powershell
.\.venv\Scripts\python.exe check_postgres.py
```

Ketiga nama berikut harus terdeteksi. Di DBeaver, refresh daftar tabel pada schema `bronze_promas`.

| Tabel | Fungsi |
|---|---|
| `Outstanding` | Tabel induk untuk partisi harian. |
| `etl_monitoring` | Riwayat penarikan dan total sumber serta staging. |
| `cp_Outstanding` | Progres batch untuk melanjutkan penarikan yang terputus. Wajar jika kosong setelah penarikan sukses. |

Perintah langkah 3 boleh dijalankan ulang. Tabel yang sudah cocok dipertahankan. Tabel monitoring standar versi lama dapat menerima kolom tambahan. Jika struktur tidak cocok, transaksi dibatalkan. Jangan hapus tabel lama. Jika `Outstanding` masih tabel biasa V1, lihat bagian migrasi di bawah.

Sampai di sini persiapan tabel selesai. Tidak perlu menjalankan `main.py` atau Task Scheduler untuk membuat tabel. Jadwal Windows dari laptop lama perlu disiapkan terpisah. Hindari mengaktifkan dua jadwal untuk tujuan produksi yang sama.

## Persiapan sebelum penarikan pertama

Jika sudah menyelesaikan panduan pindah laptop, cukup isi `AS_OF_DATE` untuk mode development dan jalankan `date_control.py` sebelum uji pertama. Pada alur manual berikut, `create_table.py` hanya menyiapkan induk `Outstanding`. Untuk menyiapkan ketiga tabel lokal sekaligus, gunakan langkah 3 di atas.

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

## V4 Tahap 1 - Satu transaksi per percobaan

`main.py` memulai setiap percobaan dari batch pertama. Lock tanggal, staging, seluruh COPY, validasi, dan attach atau replace berada dalam satu transaksi PostgreSQL. Commit dilakukan sekali setelah verifikasi. Dry run membatalkan transaksi data. Monitoring memakai koneksi terpisah sehingga riwayat tetap tersedia setelah rollback.

Selama transisi, simpan tabel dan histori lama. ETL mengabaikan `SOURCE_SNAPSHOT_VERIFIED` dan checkpoint lama. Jika status commit `UNKNOWN`, periksa partisi tujuan sebelum mengulang. Untuk menguji alur ini di `datamart_dev`, jalankan `python integration_transaction.py` dengan `DB_ENV=development`.

## V4 Tahap 3 - Struktur monitoring di development

Gunakan akun PostgreSQL yang bisa membuat schema di `datamart_dev`. Dari folder proyek, jalankan uji [struktur monitoring](sql/etl_monitoring.sql) di PowerShell.

```powershell
$env:DB_ENV = 'development'
.\.venv\Scripts\python.exe integration_monitoring_schema.py
```

Skrip membatalkan transaksi uji setelah memeriksa struktur dan aturan penyimpanan. Untuk memasang struktur setelah uji lulus, jalankan `integration_monitoring_schema.py` dengan opsi `--apply`.

```powershell
.\.venv\Scripts\python.exe integration_monitoring_schema.py --apply
```

Di DBeaver, refresh `datamart_dev → Schemas → etl_monitoring → Tables`. Tabel `job_run` menyimpan ringkasan tiap eksekusi dan `batch_run` menyimpan detail tiap percobaan dan batch. Pada Tahap 3, ETL masih mencatat proses ke `bronze_promas.etl_monitoring`. Pengisian otomatis kedua tabel baru dijadwalkan pada Tahap 4 dan 5.

## V2 Tahap 3B - Resume dan checkpoint (arsip sebelum V4)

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

## V2 Tahap 4B.1 - Tutorial Windows Task Scheduler

### 1. Periksa konfigurasi

Buka PowerShell di folder proyek, misalnya E:\ETL. Ikuti bagian Instalasi terlebih dahulu. Pastikan file .env, Python di .venv, mapping dan tabel induk sudah tersedia. Pertahankan pengaturan lokal berikut di .env.

~~~ini
APP_ENV=development
TIMEZONE=Asia/Jakarta
DRY_RUN=true
REPLACE_PARTITION=false
~~~

File run_etl.bat memanggil scheduled_etl.py dari .venv. Peluncur ini menjalankan fungsi main() di main.py. Hanya proses tersebut yang memakai APP_ENV=production untuk menghitung kemarin menurut TIMEZONE. Tanggal manual tetap berlaku jika menjalankan main.py langsung dalam mode development. Database tetap mengikuti konfigurasi koneksi. Peluncur selalu mematikan replace dan secara default memaksa dry run, termasuk jika DRY_RUN di .env bernilai false.

### 2. Uji manual

~~~powershell
Set-Location E:\ETL
.\run_etl.bat --simulate
$LASTEXITCODE
~~~

Simulasi berlangsung sekitar lima detik dan hanya menulis log. Periksa H-1, misalnya pada 30 Desember hasilnya 29 Desember. Saat MySQL sepi, jalankan uji nyata berikut.

~~~powershell
.\run_etl.bat
$LASTEXITCODE
~~~

**Dry run tetap menjalankan query penuh di MySQL produksi jika tanggal perlu ditarik.** PostgreSQL membatalkan perubahan data di akhir uji. Riwayat monitoring tetap tersimpan. Jangan menjalankan uji manual berbarengan dengan tugas terjadwal.

### 3. Buat atau periksa jadwal

Tekan Win + R, ketik taskschd.msc, tekan Enter dan buka Task Scheduler Library. Cari **ETL Outstanding H-1**. Jika sudah ada, klik dua kali untuk memeriksa pengaturan. Jangan membuat jadwal kedua.

Jika belum ada, gunakan PowerShell dari folder proyek. Perintah pertama membuat tugas simulasi sementara, menguji pemicu dan eksekusi bersamaan, lalu menghapus tugas simulasi. Perintah kedua mendaftarkan jadwal harian dalam keadaan nonaktif. Perintah terakhir mengaktifkannya setelah uji berhasil.

~~~powershell
.\schedule_windows.ps1 -Test
.\schedule_windows.ps1 -At '01:00'
Enable-ScheduledTask -TaskName 'ETL Outstanding H-1'
~~~

Untuk membuatnya lewat menu **Create Task** atau memeriksa hasil skrip, gunakan pengaturan berikut.

| Tab | Pengaturan |
|---|---|
| General | Nama ETL Outstanding H-1. Gunakan akun Windows yang bisa membaca proyek dan menulis log. Pilih Run only when user is logged on. Tidak perlu hak administrator. |
| Triggers | New → On a schedule → Daily → setiap 1 hari pukul 01.00 waktu Windows. Pastikan zona waktu Windows sesuai WIB. |
| Actions | Start a program. Program/script diisi C:\Windows\System32\cmd.exe. Gunakan argumen di bawah dan isi Start in dengan E:\ETL tanpa tanda kutip. Sesuaikan jika lokasi proyek berbeda. |
| Conditions | Pastikan komputer menyala, terhubung ke jaringan dan tersambung ke listrik sesuai kondisi daya tugas. |
| Settings | Pilih Do not start a new instance. Biarkan penjadwalan ulang otomatis saat gagal nonaktif karena ETL sudah menangani retry. |

Argumen untuk **Add arguments** dalam mode uji nyata adalah

~~~text
/d /s /c ""E:\ETL\run_etl.bat""
~~~

Akun harus tetap login. Layar boleh terkunci. Jika komputer mati, tidur atau pengguna logout, jadwal bisa terlewat. Periksa Next Run Time sesudah mengaktifkan tugas. H-1 dihitung saat proses dijalankan, sehingga eksekusi berikutnya tidak otomatis mengisi tanggal yang terlewat.

### 4. Baca hasil

Klik Refresh di Task Scheduler. Last Run Result 0x0 bisa berarti uji berhasil, data tersimpan atau SKIP. Periksa mode dan status di log. Nama file menggunakan tanggal mulai menurut Windows. Eksekusi pada hari yang sama menambahkan baris. Log etl_YYYYMMDD.log yang tanggalnya lebih dari 30 hari dibersihkan saat peluncur berjalan.

~~~powershell
Get-ScheduledTaskInfo -TaskName 'ETL Outstanding H-1'
Get-Content ".\logs\etl_$(Get-Date -Format yyyyMMdd).log" -Tail 25
~~~

Di PostgreSQL, periksa eksekusi terakhir.

~~~sql
SELECT id, as_of_date, dry_run, status, total_batch, total_rows, retry_count, start_time, end_time
FROM bronze_promas.etl_monitoring
WHERE job_name = 'Outstanding'
ORDER BY id DESC LIMIT 5;
~~~

Hasil dry run yang lulus menunjukkan SUCCESS dengan dry_run=true dan UJI PASSED serta ROLLED BACK di log. SKIP berarti data sudah tersedia. Simulasi tidak membuat baris monitoring.

### 5. Ubah jadwal, tangani kendala atau hentikan tugas

- Klik kanan tugas → Properties → Triggers → Edit untuk mengganti jam. Disable menghentikan pemicu berikutnya. Enable mengaktifkan kembali.
- End menghentikan proses aktif secara paksa. Sebisa mungkin tunggu selesai. Jika terpaksa dihentikan, periksa log, sesi yang masih aktif, data tujuan dan checkpoint sebelum mencoba lagi. Monitoring dapat tertinggal di RUNNING.
- Jika log tidak muncul, periksa jalur Actions, akses folder, .venv dan akun login. Jika tugas tidak mulai, periksa juga daya, zona waktu, Next Run Time dan tab History.
- Kode 1 berarti gagal. Periksa pesan terakhir. Kode 2 dapat berarti argumen salah atau UNKNOWN. Untuk UNKNOWN, periksa tujuan dan checkpoint sebelum mengulang. Kode 130 menandakan interupsi.
- Jika monitoring gagal, gunakan log untuk memastikan hasil. Jangan mengulang commit hanya karena catatan monitoring tidak tersedia.

### 6. Beralih ke penyimpanan permanen

Setelah pengujian berhasil dan tujuan sudah dipastikan benar, nonaktifkan tugas, tunggu proses selesai, lalu buka Properties → Actions → Edit. Ubah **Add arguments** menjadi

~~~text
/d /s /c ""E:\ETL\run_etl.bat" --commit"
~~~

Simpan dan aktifkan lagi. Opsi --commit menyimpan hasil penuh meskipun .env masih berisi DRY_RUN=true. Periksa SUCCESS, dry_run=false dan jumlah data setelah eksekusi. Untuk kembali ke uji, nonaktifkan tugas, hapus --commit sesuai contoh awal, lalu aktifkan kembali.

## V2 Tahap 5A - Pilihan PostgreSQL

Buka `.env` lokal. Gunakan `DB_ENV=development` untuk database dev. Isi `POSTGRES_DEV_HOST`, `POSTGRES_DEV_PORT`, `POSTGRES_DEV_DATABASE`, `POSTGRES_DEV_SCHEMA`, `POSTGRES_DEV_USER` dan `POSTGRES_DEV_PASSWORD` sesuai koneksi dev.

Untuk menyiapkan server produksi, isi variabel yang sama dengan awalan `POSTGRES_PROD_`. Password boleh kosong jika server mengizinkan. Simpan kredensial hanya di `.env`.

Periksa koneksi tanpa membuat tabel atau menarik data.

~~~powershell
.\.venv\Scripts\python.exe check_postgres.py
~~~

Perintah memeriksa nama database, schema, hak USAGE dan CREATE, serta keberadaan tabel ETL. Untuk memeriksa produksi, pilih `DB_ENV=production` di `.env` dan jalankan pemeriksaan tersebut. Variabel lingkungan Windows dapat mengalahkan nilai di file. Kembalikan `DB_ENV=development` setelah pemeriksaan.

`APP_ENV` mengatur tanggal posisi. `DB_ENV` memilih tujuan PostgreSQL. Jadwal Windows memaksa `DB_ENV=development` dan tetap menggunakan H-1. Pembuatan tabel masuk Tahap 5B.

## V2 Tahap 5B - Menyiapkan tiga tabel PostgreSQL produksi

Gunakan prepare_tables.py dari folder proyek. Perintah ini hanya menyiapkan struktur. Tidak perlu menjalankan main.py atau membuka MySQL. File metadata/column_mapping.json hasil Tahap 3 harus tersedia. Pastikan profil PostgreSQL development dan produksi dari Tahap 5A sudah diisi dengan benar.

1. Pastikan database dan schema produksi sudah ada. Isi `POSTGRES_PROD_*` dan pastikan `POSTGRES_DEV_HOST` benar agar program dapat membedakan kedua server. Pilih `DB_ENV=production` di `.env`, simpan, lalu buka PowerShell baru di folder proyek. Jalankan pemeriksaan tanpa konfirmasi dan tanpa perubahan.

~~~powershell
.\.venv\Scripts\python.exe prepare_tables.py
~~~

2. Cocokkan `DB_ENV`, host, port, database dan schema dengan tujuan produksi. Jika muncul `Belum tersedia` dan tujuan sudah benar, jalankan perintah berikut. Perintah yang sama juga dapat memperbarui tabel monitoring standar versi lama.

~~~powershell
.\.venv\Scripts\python.exe prepare_tables.py --apply
~~~

   Program menampilkan tujuan lagi. Ketik persis `PRODUCTION` lalu tekan Enter hanya jika semua detail sesuai. Tekan Enter tanpa mengetik untuk batal. Salah ketik juga membatalkan proses sebelum koneksi dibuka. Konfirmasi ini khusus `prepare_tables.py --apply` di produksi. Perintah ini tidak menarik data MySQL dan tidak mengubah jadwal Windows.

3. Periksa log. Program mencocokkan alamat koneksi dan port dengan konfigurasi produksi, menolak alamat development, lalu memeriksa database, akun, schema, hak USAGE dan CREATE. Pemeriksaan alamat memakai tujuan koneksi klien karena alamat internal server bisa berbeda.
4. Ketiga tabel diperiksa dalam satu transaksi. Jika ada struktur yang salah, proses berhenti dan perubahan dalam transaksi dibatalkan. Tabel yang sudah cocok dipertahankan beserta isinya. Jika ada perbedaan, periksa nama tabel dan kolom di pesan kesalahan sebelum melanjutkan. Jangan menghapus tabel lama.
5. Sesudah commit, koneksi kedua memeriksa struktur dan memastikan tabel yang baru dibuat kosong. Jika koneksi kedua gagal, periksa kembali dengan perintah tanpa opsi. Perubahan yang sudah di-commit tetap tersimpan. Eksekusi ulang --apply pada struktur yang sesuai menghasilkan "Dibuat 0 tabel".

| Tabel | Yang perlu diperiksa |
|---|---|
| Outstanding | 79 kolom, UNIQUE (as_of_date, idGadai), induk RANGE (as_of_date). Partisi harian dibuat saat penarikan. |
| etl_monitoring | 20 kolom, primary key id otomatis. |
| cp_Outstanding | 8 kolom, primary key position. |

### V2 Tahap 6A — Total sumber

Saat monitoring dimulai, ETL melengkapi tabel lama dengan susunan standar 12 atau 16 kolom menjadi 20 kolom. Untuk menyiapkannya lebih awal di produksi, gunakan `prepare_tables.py --apply` setelah memeriksa target dan struktur seperti di atas. Akun memerlukan hak ALTER. Riwayat lama tetap ada dan kolom baru bernilai `NULL`.

Setiap batch memperbarui satu baris per penarikan. `source_count` menghitung semua baris. `source_sum_pokok_awal`, `source_sum_saldo_pokok` dan `source_sum_saldo_bunga` menjumlahkan nominal MySQL sampai batch terakhir yang selesai. Nilai kosong dilewati. Jika seluruh nilai kosong, hasil SUM tetap `NULL`. Saat resume, ETL menghitung ulang bagian sumber yang sudah diverifikasi agar tidak dihitung dua kali.

### V2 Tahap 6B — Total staging

Setelah batch terakhir, PostgreSQL menghitung jumlah baris dan tiga total nominal dari seluruh staging dalam satu query. Saat resume, batch sebelumnya ikut dihitung. Saat retry, empat nilai staging dikosongkan sampai semua batch selesai lagi. Nilai nol berbeda dari `NULL`. Contohnya, jika seluruh saldo bunga kosong, hasil penjumlahannya tetap `NULL`.

Saat dry run, riwayat tetap tersimpan setelah rollback. Periksa juga status penarikan karena total staging dicatat sebelum validasi akhir dan attach. SHA-256 tetap digunakan untuk checkpoint dan pemeriksaan saat resume.

### V2 Tahap 6C — Validasi sebelum attach

Setelah batch terakhir, ETL membandingkan total sumber dari percobaan aktif dengan hasil satu query staging pada koneksi ETL. Riwayat monitoring tidak dibaca ulang sehingga total dari percobaan lama tidak ikut dibandingkan. PostgreSQL juga menghitung tanggal yang salah, jumlah ID terisi dan jumlah ID unik. Pada jalur checkpoint, ETL mengunci staging selama validasi hingga transaksi selesai.

- Jumlah baris harus sama dan lebih dari nol. Semua tanggal harus sesuai dan setiap `idGadai` harus terisi serta unik.
- Total `pokokAwal`, `saldoPokok` dan `saldoBunga` harus sama persis dalam bentuk desimal. Dua hasil SUM yang sama-sama `NULL` cocok jika agregasi selesai. Nilai `NULL` berbeda dari nol.
- Jika hasil hilang atau berbeda, ETL mencatat `FAILED` tanpa retry otomatis. Partisi aktif tetap utuh. Jika lolos, attach atau replace dan verifikasi dilakukan dalam satu transaksi. Dry run membatalkan transaksi setelah pengujian. Jika hasil commit tidak pasti, periksa tujuan sebelum mengulang.
- Log memisahkan agregasi beserta pencatatan monitoring, perbandingan hasil, attach beserta verifikasi dan total finalisasi sejak batch terakhir. Total finalisasi berbeda dari durasi penarikan penuh.

**Batas pemeriksaan.** COUNT dan SUM tidak membandingkan semua kolom per baris. Perubahan nama atau saldo yang tertukar antar-ID bisa lolos jika totalnya sama. Finalisasi normal tidak lagi mengirim semua baris staging ke Python untuk SHA-256.

Periksa riwayat dengan query berikut.

```sql
SELECT id, as_of_date, dry_run, status, total_batch, source_count, staging_count,
       source_sum_pokok_awal, staging_sum_pokok_awal,
       source_sum_saldo_pokok, staging_sum_saldo_pokok,
       source_sum_saldo_bunga, staging_sum_saldo_bunga
FROM bronze_promas.etl_monitoring
ORDER BY id DESC LIMIT 5;
```

Setelah selesai, kembalikan `DB_ENV` di `.env` ke profil yang ingin dipakai berikutnya. Tutup sesi persiapan produksi. Untuk uji sintetis gunakan profil development di sesi PowerShell terpisah. Skrip menolak profil produksi dan membatalkan transaksi uji di akhir.

~~~powershell
$env:DB_ENV = 'development'
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe integration_prepare.py
~~~

Tutup sesi uji setelah selesai. Penarikan data ke produksi masuk Tahap 5C. Peluncur Windows tetap menggunakan database development.

## V2 Tahap 5C - Membaca hasil dry run produksi

Pengujian manual menggunakan DB_ENV=production, APP_ENV=development, AS_OF_DATE=2026-12-26, DRY_RUN=true dan REPLACE_PARTITION=false. Gunakan sesi PowerShell terpisah untuk memilih produksi. Tutup sesi setelah pengujian. Jadwal Windows tetap memakai development.

Pastikan MySQL sedang sepi dan tabel tanggal uji belum berisi data. Jalankan pemeriksaan struktur terlebih dahulu dengan prepare_tables.py. Pengujian berikut menjalankan query MySQL produksi, termasuk saat memakai --limit.

~~~powershell
$env:DB_ENV = 'production'
$env:APP_ENV = 'development'
$env:AS_OF_DATE = '2026-12-26'
$env:DRY_RUN = 'true'
$env:REPLACE_PARTITION = 'false'
.\.venv\Scripts\python.exe prepare_tables.py
.\.venv\Scripts\python.exe main.py --limit 1000
~~~

Setelah log menunjukkan UJI PASSED dan ROLLED BACK, periksa data dari koneksi PostgreSQL lain. Lanjutkan satu per satu dengan --limit 50000, lalu tanpa --limit. Jika SKIP, hentikan pengujian dan periksa tanggal tujuan. Status SUCCESS pada monitoring dengan dry_run=true menunjukkan uji berhasil setelah rollback.

~~~sql
SELECT id, as_of_date, dry_run, status, total_rows, total_batch, retry_count
FROM bronze_promas.etl_monitoring
WHERE as_of_date = DATE '2026-12-26'
ORDER BY id DESC;
~~~

Bandingkan jumlah baris tujuan, partisi dan checkpoint sebelum dan sesudah uji. Penyimpanan permanen memerlukan instruksi pengguna terpisah.
