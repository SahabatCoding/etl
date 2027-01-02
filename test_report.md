# Laporan pengujian ETL Outstanding V1

Pengujian pada 30 Desember 2026 di Windows menggunakan Python 3.14. Tanggal posisi 27 Desember 2026 dipilih dari konfigurasi development dan diperiksa READY sebelum pengujian. Ukuran batch 50.000, jumlah kolom 79. Target adalah `datamart_dev`, tabel `bronze_promas."Outstanding"`.

## Hasil per langkah

- **9.1 Lulus.** Seluruh 79 unit test awal lulus. Setelah tambahan dua tes pembatas hasil, 81 tes lulus. Uji simulasi memastikan satu SELECT utama untuk beberapa batch, penolakan batas hasil pada mode commit, dan penghentian sebelum MySQL dibuka ketika SKIP.
- **9.2 Lulus.** Empat skenario sintetis lulus di PostgreSQL. Uji tanpa commit, duplikasi antarbatch dan tanggal salah berakhir rollback. Uji commit dua batch menyimpan tiga baris. Koneksi kedua mengonfirmasi hasil dan data pembanding tetap utuh. Tabel uji telah dihapus.
- **9.3 Lulus.** Satu batch 1.000 baris cocok dengan tujuan dalam transaksi. Sesudah rollback, koneksi kedua menemukan 0 baris.
- **9.4 Lulus.** Satu batch 50.000 baris cocok dengan tujuan dalam transaksi. Sesudah rollback, koneksi kedua menemukan 0 baris.
- **9.5 Lulus.** Uji penuh mencakup enam batch 50.000 dan satu batch 46.627. Total sumber dan tujuan masing-masing 346.627 sebelum rollback. Tidak ada duplikasi atau tanggal salah. Koneksi kedua melihat nol baris setelah rollback.
- **9.6 Percobaan pertama terhenti.** Batch pertama 50.000 baris selesai dalam 38,63 detik. Saat batch kedua, PostgreSQL menunggu klien lebih dari lima menit dan sesi MySQL sudah tidak terlihat. Proses uji dihentikan sebelum commit. Koneksi kedua mengonfirmasi nol baris pada tanggal uji dan sesi lama PostgreSQL telah tertutup. Durasi akhir dan RAM puncak tidak tersedia. Penyebab gangguan koneksi belum terkonfirmasi. Sebelum pengulangan, batas waktu kirim sesi ETL dinaikkan dari 60 menjadi 3.600 detik. Nilai global MySQL tetap 60 detik. Semua 81 unit test lulus setelah perubahan.
- **9.6 Lulus pada pengulangan.** Tujuh batch lolos validasi. PostgreSQL mengonfirmasi satu commit. Koneksi terpisah menemukan 346.627 baris dan 346.627 kontrak unik pada tanggal posisi.
- **9.7 Lulus.** Pemanggilan ulang mode commit memeriksa PostgreSQL aktual. Pengaman uji pada fungsi koneksi MySQL mencatat nol percobaan. Program mengembalikan SKIP dalam 0,095 detik dengan RAM puncak 52,7 MiB. Verifikasi ulang tetap menghasilkan 346.627 baris dan 346.627 kontrak unik.

## Performa penarikan aktual

| Tahap | Mode | Batch | Sumber | Tujuan sebelum akhir transaksi | SELECT (detik) | Total (detik) | Baris/detik | RAM puncak (MiB) | Transaksi |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 9.3 | Uji terbatas | 1 | 1.000 | 1.000 | 0,743 | 3,559 | 281,0 | 57,8 | ROLLED BACK |
| 9.4 | Uji terbatas | 1 | 50.000 | 50.000 | 0,725 | 33,238 | 1.504,3 | 237,1 | ROLLED BACK |
| 9.5 | Uji penuh | 7 | 346.627 | 346.627 | 0,726 | 270,445 | 1.281,7 | 420,6 | ROLLED BACK |
| 9.6a | Commit terhenti | 1 selesai | Belum lengkap | Belum dihitung | 0,740 | — | — | — | Sesi ditutup, 0 tersimpan |
| 9.6b | Commit penuh | 7 | 346.627 | 346.627 | 0,767 | 225,997 | 1.533,8 | 421,3 | COMMITTED |

### Durasi tiap batch dalam detik

| Tahap | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 9.3 | 2,63 | — | — | — | — | — | — |
| 9.4 | 32,14 | — | — | — | — | — | — |
| 9.5 | 30,92 | 84,18 | 48,74 | 18,10 | 33,22 | 32,36 | 20,97 |
| 9.6a | 38,63 | terhenti | — | — | — | — | — |
| 9.6b | 43,82 | 66,01 | 25,59 | 29,06 | 15,26 | 19,36 | 23,50 |

Waktu SELECT diukur dari eksekusi hingga metadata hasil diterima. Pembacaan baris berikutnya termasuk dalam durasi tiap batch bersama COPY. Durasi total diukur sejak awal fungsi utama hingga akhir ETL, tanpa verifikasi dari koneksi kedua. RAM puncak adalah peak working set Python pada Windows.

## Batas verifikasi

Validasi teknis lulus untuk volume aktual 346.627 baris. Kapasitas satu juta baris dan eksekusi Linux belum diuji. Jumlah sumber dihitung dari satu aliran SELECT per penarikan. Tidak ada laporan bisnis pembanding di proyek sehingga saldoPokok, saldoBunga dan saldoPokokReal belum direkonsiliasi. Mode commit hanya berlaku pada proses uji terkait. Konfigurasi lokal tetap DRY_RUN=true.

## V2 Tahap 1 - Migrasi partisi harian

- PostgreSQL 18.7, database `datamart_dev`, schema `bronze_promas`. Sebelum migrasi, ukuran total tabel V1 sekitar 272 MB. Ada satu tanggal historis, 27 Desember 2026.
- 86 unit test lulus. Uji integrasi sintetis memakai enam tanggal dengan pergantian bulan, tahun, dan hari kabisat. Duplikasi pada hari yang sama ditolak dan ID yang sama pada tanggal berbeda diterima.
- Konflik nama backup dan dependensi view menghentikan migrasi uji. Perubahan isi kolom yang disengaja terdeteksi meski jumlah baris tidak berubah. Rollback menjaga tabel sumber dan membersihkan objek uji.
- Migrasi aktual berhasil dalam satu transaksi. Koneksi terpisah memverifikasi kesamaan 79 kolom induk dengan backup, hak akses, jumlah per tanggal dan lokasi fisik. Seluruh 346.627 baris berada di `Outstanding_20261227` dengan 346.627 kontrak unik. Batas bawah 2026-12-27 termasuk, batas atas 2026-12-28 tidak termasuk.
- Tabel asli tersedia sebagai `Outstanding_v1_backup`. Eksekusi ulang migrasi tidak menambah baris atau partisi. Tidak ada penarikan MySQL dalam pengujian ini.
- Kontrol tanggal setelah migrasi menghasilkan SKIP untuk 2026-12-27 dan READY untuk 2026-12-26. READY memeriksa keberadaan data saja. Tanggal 26 belum memiliki partisi.

## V2 Tahap 2 - Staging, attach dan replace

- 93 unit test lulus. Pengujian mencakup validasi konfigurasi, penghentian sebelum membuka MySQL, penguncian tanggal, transaksi, dan penolakan commit untuk hasil terbatas.
- Uji integrasi PostgreSQL di induk sintetis terpisah lulus. Proses kedua untuk tanggal yang terkunci ditolak. Tanggal baru dapat diisi tanpa membuat partisi manual. Partisi kosong berhasil diganti dan diarsipkan.
- Koneksi pemeriksa terpisah melihat satu partisi aktif per tanggal. Dua kali replace menyimpan dua backup berbeda. Data tanggal pembanding tetap utuh dan tidak ada staging tersisa.
- Hasil FAILED pada duplikasi dan simulasi gangguan setelah DETACH memang diharapkan. Rollback mempertahankan partisi semula. Dry run juga mengembalikan keadaan sebelum pengujian.
- Uji regresi integration_copy.py dan integration_partition.py lulus. Pengujian date_control.py pada 2026-12-27 menghasilkan SKIP dengan replace nonaktif dan REPLACE saat diaktifkan hanya untuk proses pemeriksaan. Tidak ada penarikan MySQL maupun penggantian partisi asli.

## V2 Tahap 3A - Retry otomatis

- Semua 104 unit test lulus. Simulasi jeda mencatat 30, 60 dan 120 detik untuk empat percobaan. Saat retry dinonaktifkan atau batasnya nol, hanya ada satu percobaan.
- Pengujian mencakup pemeriksaan ulang tanggal hingga SKIP, kegagalan autentikasi dan validasi, interupsi, rollback tidak terkonfirmasi, commit UNKNOWN, serta penolakan commit dengan batas hasil.
- integration_staging.py lulus dengan tabel PostgreSQL terpisah. Timeout disimulasikan setelah ID 3 dan 6 ditulis di dua batch. Saat jeda, koneksi sudah tertutup, kunci dapat diambil lagi, partisi lama berisi ID 1 dan 2, dan staging sudah bersih.
- Percobaan kedua menulis ID 3, 6 dan 7 dari awal. Koneksi pemeriksa menemukan satu partisi aktif tanpa duplikasi dan satu backup berisi ID 1 dan 2. Simulasi deadlock berulang setelah DETACH mempertahankan partisi lama saat batas retry tercapai.
- Dry run tidak menyimpan perubahan. Jeda dan gangguan disimulasikan tanpa mengakses MySQL produksi.

## V2 Tahap 3B - Checkpoint

- Uji integrasi sintetis integration_checkpoint.py lulus untuk resume, restart dan perubahan isi sumber dengan jumlah serta ID sama.
- Resume memverifikasi prefix dari SELECT yang sama. Snapshot konsisten MySQL harus diverifikasi pengelola sebelum SOURCE_SNAPSHOT_VERIFIED diaktifkan. MySQL produksi belum diuji.

## V2 Tahap 4A - Monitoring

- 108 unit test lulus, termasuk penanganan kegagalan monitoring tanpa mencatat pesan sensitif.
- integration_monitoring.py lulus menggunakan tabel sintetis PostgreSQL terpisah. Koneksi pemeriksa melihat progres dan riwayat setelah rollback transaksi lain.
- MySQL produksi tidak diakses dalam pengujian ini.

## V2 Tahap 4B.1 - Windows Task Scheduler

Pengujian 30 Desember 2026 di Windows, zona waktu WIB.

- 113 unit test lulus. Cakupan termasuk H-1 saat pergantian bulan dan tahun, mode aman, filter log, retensi lebih dari 30 hari, penambahan log, direktori dengan spasi dan penerusan kode keluar 2 serta 130.
- Simulasi manual dari C:\Windows berhasil. Pemicu sementara Task Scheduler menjalankan simulasi sekali. Permintaan kedua saat tugas aktif diabaikan dengan IgnoreNew. LastTaskResult 0. Tugas sementara dihapus.
- Uji nyata manual melalui run_etl.bat pada jam sepi menggunakan DRY_RUN=true dan REPLACE_PARTITION=false. Posisi 29 Desember 2026. Tujuh batch, 344.802 baris sumber dan tujuan dalam transaksi, selisih nol, tanpa duplikasi atau tanggal salah. Durasi 419,562 detik, kode keluar 0.
- Koneksi PostgreSQL lain melihat RUNNING pada batch pertama dan SUCCESS dengan dry_run=true, 7 batch serta 0 retry setelah rollback. Jumlah baris tujuan untuk tanggal tersebut tetap nol. Tabel checkpoint tidak ada sebelum maupun sesudah uji. Konfigurasi development tetap sama.
- Tugas ETL Outstanding H-1 aktif dengan status Ready. Jadwal pertama 31 Desember 2026 pukul 01.00 WIB. Akun harus login dan komputer aktif dengan daya listrik. Eksekusi harian pertama belum diamati. Mode commit tidak dijalankan pada data produksi.

## V2 Tahap 5A - Konfigurasi PostgreSQL

- 115 unit test lulus, termasuk pilihan database dan penolakan konfigurasi tidak lengkap.
- Pemeriksaan baca saja pada development berhasil. Schema tersedia dengan USAGE dan CREATE.

### Verifikasi koneksi produksi

- Pemeriksaan baca saja berhasil pada host produksi yang berbeda dari development. Nama database dan schema keduanya sama, yaitu `datamart_dev` dan `bronze_promas`. Akun yang dipakai berbeda.
- Schema produksi memberikan USAGE dan CREATE. Tabel Outstanding, monitoring dan checkpoint belum terdeteksi.
- Tidak ada tabel atau data yang diubah.

## V2 Tahap 5B - Persiapan PostgreSQL produksi

- 121 unit test lulus dengan DB_ENV=development. Uji integrasi integration_prepare.py di development lulus untuk tiga tabel baru, pengulangan, tabel yang tersedia sebagian, default yang salah dan kegagalan setelah pembuatan tabel pertama. Rollback menjaga data lama dan koneksi lain memastikan objek sintetis tidak tersisa.
- Pemeriksaan awal produksi menemukan nol tabel atau view di schema tujuan. Alamat koneksi cocok dengan host produksi dan berbeda dari development. Alamat internal PostgreSQL berbeda dari alamat yang digunakan klien. Database, akun, schema, USAGE dan CREATE sesuai.
- Satu transaksi membuat Outstanding (79 kolom), etl_monitoring (12) dan cp_Outstanding (8). Koneksi kedua memeriksa identitas tabel, tipe objek, urutan, nama, tipe dan aturan NULL kolom, default, identity, kunci dan RANGE (as_of_date) pada induk. Ketiganya kosong.
- Pengulangan --apply membuat nol tabel. Ketiganya tetap valid dan kosong. Pemeriksaan katalog akhir menemukan hanya tiga tabel tersebut dalam schema tujuan.
- Tugas Windows H-1 tetap Ready tanpa --commit. Unit test memastikan peluncur tetap memakai development walau DB_ENV awal production. File .env tidak diubah. Tidak ada koneksi MySQL, penarikan data atau pembuatan partisi harian.

## V2 Tahap 5C - Dry run PostgreSQL produksi

Tanggal posisi 2026-12-26. Beban awal MySQL teramati 4 thread aktif dan sekitar 32 query/detik selama sampel 10 detik. Sebelum uji penuh teramati 4–5 thread dan sekitar 69 query/detik. Jadwal Windows tetap development.

| Uji | Baris sumber/tujuan | Batch | Durasi detik | Baris/detik | RAM puncak MiB |
|---|---:|---:|---:|---:|---:|
| 5C.1 | 1.000 | 1 | 4,767 | 209,8 | 63,3 |
| 5C.2 | 50.000 | 1 | 154,091 | 324,5 | 242,2 |
| 5C.3 | 346.627 | 7 | 796,449 | 435,2 | 424,7 |

Semua uji mencatat selisih nol, tanpa duplikasi atau tanggal salah, attach terverifikasi dalam transaksi dan rollback berhasil. Koneksi kedua memastikan jumlah baris tetap nol, partisi dan staging uji tidak tersisa serta checkpoint tidak berubah. Monitoring mencatat SUCCESS, dry_run=true dan nol retry untuk ketiga uji. Commit permanen 5C.4 menunggu instruksi pengguna.

## V2 Tahap 6C — Validasi dan finalisasi

Pengukuran di PostgreSQL development memakai tabel terpisah, 345.725 baris sintetis, 79 kolom dan 7 batch. ID berurutan, tanggal dan produk tetap, tiga nominal tetap dan kolom lain kosong. Waktu dihitung setelah batch terakhir hingga commit terkonfirmasi. Setiap versi diukur sekali. Koneksi kedua memeriksa jumlah baris melalui induk.

| Pengukuran | Detik |
|---|---:|
| Finalisasi 6B dengan pembacaan ulang SHA-256 (checkpoint dan monitoring dari 75cc903) | 45,356 |
| Agregasi staging dan monitoring 6C | 0,464 |
| Perbandingan hasil 6C | 0,000306 |
| Attach dan verifikasi 6C | 0,180 |
| Total finalisasi 6C termasuk kunci, pembersihan checkpoint dan commit | 0,656 |

Target di bawah satu menit tercapai pada uji lokal. Acuan produksi sebelumnya sekitar 280 detik. Beban jaringan, server dan isi baris produksi berbeda sehingga durasi produksi 6C masih perlu diukur dari log penarikan berikutnya. Pengujian ini tidak mengakses MySQL produksi.

Uji integrasi development untuk COPY, staging dan checkpoint lulus. Selisih saldo yang sengaja dibuat menggagalkan dry run dan replace sebelum attach. Koneksi kedua memastikan partisi lama tetap utuh. Uji resume menolak perubahan pada bagian sumber yang sudah disimpan. Uji jalur normal memastikan fungsi pembacaan ulang staging untuk SHA-256 tidak dipanggil.

## V4 Tahap 1 — Satu transaksi per percobaan (#25)

### Pengukuran awal dan biaya mengulang

Uji lokal di `datamart_dev` menggunakan `main.main()` dengan cursor sintetis sebagai pengganti MySQL. Waktu meliputi pembuatan baris di Python, monitoring terpisah, COPY, validasi dan penyelesaian transaksi PostgreSQL. Durasi query dan transfer jaringan MySQL berada di luar pengukuran ini.

Gunakan 1.000.000 baris dengan 79 kolom, 20 batch masing-masing 50.000 baris. Isi `idGadai` dari 1 sampai 1.000.000, `tanggalCair` dan `as_of_date` 2000-01-02, `produk` TEST, `pokokAwal` 100, `saldoPokok` 80, `saldoBunga` 5 dan kolom lain NULL. Gunakan tabel induk kosong terpisah per versi. Matikan dry run, replace, resume dan retry otomatis.

Pada percobaan pertama, salin baris ke-999.999 ke posisi terakhir untuk memicu kegagalan di batch 20. Koneksi kedua melihat nol baris di induk. Ulangi dari batch pertama dengan ID terakhir yang benar. Setelah commit, koneksi kedua melihat 1.000.000 baris.

| Versi | Sampai gagal (detik) | Tambahan untuk mengulang (detik) | Total (detik) | RAM puncak proses (MiB) |
|---|---:|---:|---:|---:|
| Sebelum V4 (`3741c70`) | 64,856 | 32,740 | 97,596 | 138,6 |
| V4 Tahap 1 | 8,786 | 9,988 | 18,774 | 138,8 |

Setiap versi diukur satu kali dengan `perf_counter` dan proses Python baru. RAM memakai `psutil.Process().memory_info().peak_wset` untuk kedua percobaan dalam proses yang sama. Versi lama menolak urutan ID saat membaca batch terakhir. V4 mendeteksi duplikasi lewat batasan unik saat COPY. Hasil ini merupakan acuan lokal untuk pengujian berikutnya.

### Uji transaksi

Jalankan `python -m unittest discover -q` dan `python integration_transaction.py` dengan `DB_ENV=development` dan mapping tersedia. Seluruh 127 unit test lulus. Uji integrasi memakai tiga baris dalam dua batch, tabel acak, dan koneksi pemeriksa terpisah.

- Commit menyimpan seluruh baris sekaligus. Selama setiap pembacaan batch, koneksi kedua hanya melihat isi awal. Tanggal yang sudah terisi menghasilkan `SKIP`.
- Dry run untuk attach dan replace membatalkan perubahan data. Selisih SUM saldoPokok yang disengaja setelah batch terakhir menghasilkan `FAILED` dan rollback. Isi dan identitas partisi lama tetap sama. Staging dan backup percobaan tidak tersisa.
- Monitoring mencatat status, mode, jumlah batch dan jumlah baris setelah rollback. Commit berhasil saat tabel checkpoint belum ada dan saat tabel uji berisi checkpoint lama dikunci eksklusif. ID 1 sampai 3 tetap dimuat meski checkpoint menunjukkan ID 2. Isi checkpoint tetap sama.

## V4 Tahap 2 — Retry dari batch pertama (#26)

Jalankan `python integration_retry.py` dengan `DB_ENV=development` di `datamart_dev`. Skrip memakai tabel terpisah, mapping 79 kolom dan data sintetis yang sama dengan #25. Selama uji, retry aktif dengan batas satu kali, jeda satu detik, ukuran batch 50.000 dan replace nonaktif. Cursor sintetis menyimulasikan MySQL 2013 saat membaca batch 10. COPY, rollback, lock, monitoring dan commit berjalan di PostgreSQL.

| Tahap | Hasil pengamatan |
|---|---|
| Percobaan 1 | Monitoring mencatat 9 batch dan 450.000 baris sebelum sumber terputus. |
| Sebelum retry | Setelah rollback, status transaksi PostgreSQL kembali ke `IDLE`. Koneksi kedua melihat 0 baris di induk, staging sudah hilang dan lock tanggal bisa diambil kembali. |
| Percobaan 2 | Lock diambil lagi. Total direset sebelum sumber dibuka. Pembacaan mulai dari ID 1 dan selesai di ID 1.000.000. |
| Setelah commit | Satu baris monitoring dengan ID yang sama, status `SUCCESS`, `retry_count=1`, 20 batch, 1.000.000 baris dan 1.000.000 ID unik untuk 2000-01-02. |

| Pemeriksaan | Sumber | Staging | Induk setelah commit |
|---|---:|---:|---:|
| COUNT | 1.000.000 | 1.000.000 | 1.000.000 |
| SUM pokokAwal | 100.000.000 | 100.000.000 | 100.000.000 |
| SUM saldoPokok | 80.000.000 | 80.000.000 | 80.000.000 |
| SUM saldoBunga | 5.000.000 | 5.000.000 | 5.000.000 |

Pada skenario terpisah, koneksi kedua mengisi tanggal 2000-01-03 saat jeda retry. Pemeriksaan ulang menghasilkan `SKIP` dan sumber hanya dibuka satu kali.

Seluruh 129 unit test lulus dengan `python -m unittest discover -q`. Simulasi timeout sebelum transaksi dapat diulang. Dengan batas tiga retry, empat percobaan gagal menghasilkan `FAILED` setelah jeda simulasi 30, 60 dan 120 detik. Kegagalan validasi, rollback yang tidak terkonfirmasi dan commit `UNKNOWN` menghentikan retry otomatis. Untuk `UNKNOWN`, periksa partisi tujuan sebelum menjalankan ulang secara manual.

Uji regresi `integration_transaction.py` dan `integration_staging.py` juga lulus.

## V4 Tahap 3 — Struktur etl_monitoring (#27)

Uji `integration_monitoring_schema.py` lulus di `datamart_dev` dengan `DB_ENV=development`. Transaksi data uji di-rollback sebelum pemasangan melalui `--apply`. Koneksi baru memverifikasi struktur setelah commit dan pengulangan DDL. Seluruh 129 unit test lulus.

| Pemeriksaan | Hasil |
|---|---|
| Nama dan tipe kolom | `job_run` dan `batch_run` masing-masing memiliki 22 kolom sesuai desain. |
| Primary key dan indeks | PostgreSQL menghasilkan `run_id` dan `batch_id` otomatis. Indeks pada `job_run.as_of_date` valid. |
| Keunikan batch | Duplikat batch 1 pada percobaan 1 ditolak. Batch 1 pada percobaan 2 untuk job yang sama diterima. |
| Relasi dan kolom wajib | ID job yang tidak terdaftar ditolak oleh foreign key. Nilai NULL pada `run_id`, `attempt_no` atau `batch_no` ditolak. |
| Hasil pengukuran | Nilai nol tersimpan sebagai nol. Hasil yang belum diisi tetap NULL. |
| Data setelah pemasangan | Kedua tabel baru berisi 0 baris. Tabel lama `bronze_promas.etl_monitoring` berisi 7 baris dengan ID tertinggi 7 sebelum dan sesudah pemasangan. |
