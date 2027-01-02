# ETL Outstanding

Kerjakan per tahap. Lanjut setelah tahap sebelumnya berhasil. Gunakan bahasa yang mudah dipahami junior programmer.

## V1

1. Konfigurasi `.env` dan tes koneksi MySQL produksi serta PostgreSQL. Gunakan Python, python-dotenv, PyMySQL, psycopg 3, logging dan datetime. Development di Windows, produksi di Linux.
2. Baca struktur dan tipe data kedua database.
3. Petakan tipe data hasil query. Pertahankan query asli dan kapitalisasi nama kolom MySQL. Tambahkan `idGadai` dan `as_of_date`.
4. Buat otomatis tabel `bronze_promas."Outstanding"` di database `datamart_dev` jika belum ada. Gunakan kunci unik gabungan `as_of_date` dan `idGadai`.
5. Gunakan tanggal manual dari `.env` saat development dan H-1 otomatis saat produksi. Hentikan jika tanggal tersebut sudah dimuat.
6. Jalankan query sekali per tanggal. Baca dengan streaming cursor per 50.000 baris dan gunakan COPY langsung ke PostgreSQL. Estimasi 1 juta baris per hari.
7. Validasi jumlah baris dan duplikasi.
8. Gunakan satu transaksi PostgreSQL per tanggal. Commit setelah semua batch lolos validasi. Rollback jika gagal.
9. Uji V1.

## V2

1. Siapkan parent table dan partition harian berdasarkan `as_of_date`.
2. COPY ke staging, validasi, lalu attach partition. Replace hanya untuk penarikan ulang yang diminta, tanpa duplikasi tanggal.
3. Kerjakan Tahap 3A dan 3B secara berurutan. Uji 3A sebelum lanjut ke 3B.
   - **3A - Retry otomatis.** Pertahankan satu transaksi per tanggal. Jika terjadi gangguan sementara, ulangi dari awal setelah rollback terkonfirmasi atau jika transaksi belum dimulai. Atur batas percobaan dan jeda bertahap di `.env`. Jangan retry jika konfigurasi atau validasi gagal, atau status commit `UNKNOWN`.
   - **3B - Resume batch dan checkpoint.** Simpan setiap batch staging dan checkpoint dalam satu transaksi per batch. Kunci tanggal selama proses berjalan. Lanjutkan dari `idGadai` terakhir dengan urutan yang konsisten hanya jika sumber dipastikan tetap sama. Jika tidak, ulangi tanggal tersebut dari awal. Setelah semua data lolos validasi, lakukan attach atau replace dalam satu transaksi. `DRY_RUN` tidak boleh meninggalkan data atau checkpoint permanen.
4. Kerjakan Tahap 4A dan 4B secara berurutan. Uji 4A di Windows sebelum lanjut ke 4B.
   - **4A - Monitoring ETL.** Buat tabel `etl_monitoring` di PostgreSQL. Gunakan koneksi terpisah agar riwayat tetap tersimpan saat ETL di-rollback. Catat nama job, tanggal posisi, waktu mulai dan selesai, durasi, jumlah baris, batch, retry, status (`RUNNING`, `SUCCESS`, `FAILED`, `SKIP`, `UNKNOWN`) dan pesan error tanpa data sensitif.
   - **4B.1 - Penjadwalan otomatis di Windows.** Gunakan Windows Task Scheduler untuk menjalankan ETL harian melalui file `.bat`. Uji dengan `DRY_RUN=true` terlebih dahulu. Tarik data H-1 sesuai `TIMEZONE`, catat hasilnya di `etl_monitoring` dan simpan log harian.
   - **4B.2 - Penjadwalan otomatis di Linux.** Setelah server Linux tersedia, gunakan cron untuk menjalankan ETL setiap hari pada jam sepi server produksi. Tarik data H-1 sesuai `TIMEZONE` dan catat hasilnya di `etl_monitoring`.
5. **Konfigurasi PostgreSQL produksi.** Lewati Tahap 4B.2 sementara. Tunggu instruksi pengguna sebelum memulai Tahap 5. Kerjakan 5A, 5B dan 5C secara berurutan. Jelaskan setiap langkah dengan bahasa sederhana untuk junior programmer.
   - **5A - Konfigurasi dan uji koneksi.** Gunakan `DB_ENV` untuk memilih database tujuan dan `APP_ENV` untuk menentukan tanggal penarikan. Pertahankan konfigurasi development dan arahkan jadwal Windows ke development sampai produksi siap. Uji koneksi dan hak akses pada database dan schema produksi yang sudah tersedia tanpa mengubahnya.
   - **5B - Pembuatan dan validasi tabel.** Pastikan tabel `Outstanding` belum ada, lalu buat tabel induk dengan partisi harian berdasarkan `as_of_date`. Siapkan tabel monitoring dan checkpoint. Periksa struktur ketiganya sesuai desain V2 tanpa mengubah tabel lain.
   - **5C - Uji penarikan ke produksi.** Jalankan ETL dengan `DRY_RUN=true`. Periksa jumlah baris, tanggal, duplikasi, monitoring dan hasil rollback. Lakukan commit permanen hanya setelah pengujian berhasil dan pengguna memberi instruksi.
6. **Percepat finalisasi ETL.** Hindari membaca ulang seluruh isi staging ke Python saat validasi akhir.
   - **6A - Catat total sumber.** Saat membaca batch MySQL, hitung jumlah baris (`COUNT`) dan total nilai (`SUM`) dari kolom nominal yang disepakati. Simpan hasilnya per penarikan di tabel `etl_monitoring` PostgreSQL.
   - **6B - Catat total staging.** Setelah semua batch masuk, hitung `COUNT` dan `SUM` untuk kolom yang sama langsung di PostgreSQL. Simpan hasil staging terpisah dari total sumber pada catatan monitoring yang sama.
   - **6C - Validasi dan attach partition.** Bandingkan kedua total, periksa tanggal dan pastikan tidak ada duplikasi `idGadai`. Jika semua pemeriksaan lolos, lakukan attach partition. Jika gagal, catat `FAILED` dan hentikan proses tanpa mengubah partisi aktif.

## V3

1. **Buat view tanggal terbaru di silver.** Buat view PostgreSQL `silver_promas."Outstanding"` yang membaca tabel induk bronze. Gunakan `MAX(as_of_date)` dari bronze dan tampilkan semua baris dengan tanggal tersebut. Setelah partisi dengan tanggal lebih baru berhasil di-commit, view otomatis menampilkan tanggal itu saat dibaca. Jika bronze kosong, hasil view juga kosong.
2. **Uji V3 di development.** Muat dua tanggal dan pastikan keduanya ada di bronze, sementara silver hanya menampilkan semua baris dari tanggal terbaru. Uji juga staging gagal dan backfill tanggal lama. Pastikan pada kedua skenario itu tanggal yang tampil di silver tetap sama.
