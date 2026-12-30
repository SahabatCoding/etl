# V2 Tahap 4B.1 — Penjadwalan ETL Outstanding dengan Windows Task Scheduler

Jalankan ETL harian melalui `run_etl.bat` tanpa membuka VS Code. Gunakan monitoring dari #14. Penjadwalan Linux masuk Tahap 4B.2.

## Pekerjaan

- [ ] Buat `run_etl.bat` yang menjalankan `main.py` dengan Python dari `.venv`. Gunakan lokasi file batch sebagai direktori kerja agar bisa dijalankan dari folder mana pun. Teruskan kode keluar ETL ke Task Scheduler.
- [ ] Terapkan `APP_ENV=production` hanya pada proses terjadwal agar tanggal posisi otomatis H-1 sesuai `TIMEZONE`. Pertahankan konfigurasi development di `.env`.
- [ ] Mulai dengan `DRY_RUN=true` dan `REPLACE_PARTITION=false`. Pastikan penarikan permanen hanya aktif setelah konfigurasi diubah secara sengaja.
- [ ] Siapkan jadwal harian pada jam sepi MySQL. Sesuaikan waktu pemicu dengan zona waktu Windows. Pilih **Do not start a new instance** agar eksekusi terjadwal tidak bertumpuk.
- [ ] Simpan keluaran dan pesan kesalahan ke `logs/etl_YYYYMMDD.log` tanpa kredensial atau data nasabah. Tambahkan log jika dijalankan lagi pada hari yang sama. Abaikan folder log di Git dan bersihkan hanya log ETL yang berusia lebih dari 30 hari.
- [ ] Pastikan hasil setiap eksekusi ETL tercatat di `bronze_promas.etl_monitoring` dengan tanggal posisi, mode uji dan status yang sesuai.

## Pengujian dan kriteria selesai

- [ ] Uji di Windows secara manual dan melalui Task Scheduler. Gunakan simulasi untuk menguji pemicu, pencegahan eksekusi bersamaan, kode keluar, log dan retensi tanpa membebani MySQL produksi.
- [ ] Verifikasi perhitungan H-1, termasuk saat pergantian bulan atau tahun. Pastikan konfigurasi development tetap sama setelah proses selesai.
- [ ] Saat menguji ETL sebenarnya, jalankan dry run pada jam sepi. Periksa log dan monitoring. Pastikan rollback tidak mengubah data tujuan atau checkpoint. Jika hasilnya SKIP, pastikan MySQL tidak dibuka.
- [ ] Jalankan unit test dan catat hasil beserta keterbatasan pengujian di `test_report.md`.

## Tutorial untuk junior programmer

- [ ] Tulis tutorial langkah demi langkah di `README.md` dan sampaikan kepada pengguna setelah implementasi.
- [ ] Jelaskan konfigurasi `.env`, uji manual `run_etl.bat`, cara membuka Task Scheduler, serta pengisian General, Triggers, Actions dan Settings dengan contoh lokasi proyek dan jadwal.
- [ ] Tunjukkan cara memeriksa Last Run Result, log harian dan riwayat monitoring, mengubah jadwal, menghentikan proses, menonaktifkan tugas serta menangani kegagalan.
- [ ] Jelaskan cara beralih ke penarikan permanen setelah uji berhasil dan cara kembali ke mode uji. Tekankan bahwa dry run tetap menjalankan query MySQL jika tanggal perlu ditarik.
