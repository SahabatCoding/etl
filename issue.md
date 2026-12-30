# V2 Tahap 4A — Monitoring ETL Outstanding di PostgreSQL

Simpan riwayat setiap eksekusi ETL agar progres dan hasilnya bisa diperiksa tanpa membuka terminal. Integrasikan dengan retry #12 dan checkpoint #13. Penjadwalan Linux masuk Tahap 4B.

## Pekerjaan

- [ ] Buat tabel `bronze_promas.etl_monitoring` dengan kolom `id`, `job_name`, `as_of_date`, `dry_run`, `start_time`, `end_time`, `duration_seconds`, `total_rows`, `total_batch`, `retry_count`, `status` dan `error_message`.
- [ ] Gunakan koneksi PostgreSQL terpisah agar progres terlihat saat ETL berjalan dan riwayat tetap ada jika transaksi ETL di-rollback.
- [ ] Buat satu baris `RUNNING` per eksekusi. Retry memperbarui baris yang sama. Eksekusi baru untuk tanggal yang sama mendapat ID baru.
- [ ] Perbarui progres setiap batch. Hitung retry mulai dari nol. Saat resume, sertakan progres checkpoint yang valid. Jika mengulang dari awal, reset progres tanpa menghitung baris dua kali.
- [ ] Catat waktu selesai, durasi termasuk jeda retry, status akhir dan alasan kegagalan yang aman. Jangan simpan kredensial, isi baris nasabah atau pesan mentah dari driver database.

## Status akhir

- [ ] Gunakan `SUCCESS` setelah commit akhir terkonfirmasi, `SKIP` jika tanggal sudah terisi dan dilewati, serta `FAILED` jika proses gagal atau dihentikan sebelum commit.
- [ ] Gunakan `UNKNOWN` jika hasil commit belum pasti. Minta pemeriksaan tujuan dan checkpoint sebelum mengulang.
- [ ] Untuk uji yang lulus, catat `SUCCESS` dengan `dry_run=true` setelah rollback terkonfirmasi. Hanya riwayat monitoring yang disimpan. Data tujuan dan checkpoint sebelumnya tetap utuh.
- [ ] Jika pencatatan monitoring gagal, tampilkan peringatan yang aman. Jangan mengulang penarikan yang sudah berhasil di-commit hanya karena pembaruan monitoring gagal.

## Pengujian dan kriteria selesai

- [ ] Jalankan unit test dan uji integrasi PostgreSQL di Windows dengan tabel sintetis terpisah tanpa mengakses MySQL produksi.
- [ ] Verifikasi dari koneksi lain bahwa progres terlihat selama proses berjalan dan riwayat tetap ada setelah rollback.
- [ ] Uji semua status, dry run, retry, resume, pengulangan dari awal dan kegagalan monitoring. Pastikan jumlah baris, batch dan retry sesuai serta pesan error bebas data sensitif.
- [ ] Perbarui README dengan contoh pemeriksaan progres dan riwayat per tanggal. Catat hasil uji di `test_report.md`.
