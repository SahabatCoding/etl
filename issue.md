# V2 Tahap 1 — Parent table dan partisi harian Outstanding di PostgreSQL

Migrasikan tabel V1 dari #9 ke partisi harian berdasarkan `as_of_date` di database `datamart_dev`. Pengguna tetap mengakses data melalui `bronze_promas."Outstanding"`.

## Pekerjaan

- [ ] Sesuaikan `create_table.py` agar dapat membuat dan memvalidasi tabel induk dengan `PARTITION BY RANGE (as_of_date)`. Pertahankan 79 kolom sesuai mapping V1 dan UNIQUE gabungan `as_of_date` serta `idGadai`.
- [ ] Buat `partition.py` untuk membuat partisi `Outstanding_YYYYMMDD` secara otomatis. Batas awal termasuk tanggal posisi dan batas akhir tidak termasuk hari berikutnya. Periksa induk dan batas jika partisi sudah ada.
- [ ] Buat `migrate_v1.py`. Periksa struktur, tanggal yang tersedia, jumlah baris per tanggal, hak akses, dependensi, dan konflik nama. Jangan menimpa tabel atau backup yang sudah ada.
- [ ] Cegah penulisan ke tabel V1 selama migrasi. Buat tabel induk baru dengan nama sementara dan satu partisi untuk setiap tanggal historis. Salin seluruh data V1.
- [ ] Bandingkan jumlah baris per tanggal dan isi seluruh kolom antara tabel lama dan baru. Jika sesuai, ganti nama tabel lama menjadi `Outstanding_v1_backup` dan tabel induk baru menjadi `Outstanding`. Pastikan hak akses dan dependensi tetap berfungsi.
- [ ] Jalankan migrasi dan pertukaran nama dalam satu transaksi. Jika ada kegagalan, lakukan rollback agar tabel V1 tetap dapat digunakan.

## Pengujian dan kriteria selesai

- [ ] Tambahkan `test_partition.py` dan `integration_partition.py`. Uji dahulu dengan data sintetis di tabel terpisah, termasuk pergantian bulan dan tahun, kegagalan migrasi, serta eksekusi ulang.
- [ ] Pastikan kontrak yang sama diterima pada tanggal berbeda dan ditolak jika berulang pada tanggal yang sama.
- [ ] Setelah migrasi, verifikasi seluruh data melalui tabel induk, penempatan baris di partisi yang benar, dan ketersediaan backup V1. Eksekusi ulang tidak menggandakan data atau partisi.
- [ ] Jalankan `.\.venv\Scripts\python.exe -m unittest` dan `.\.venv\Scripts\python.exe integration_partition.py`. Catat hasil pengujian dan langkah migrasi.

## Batasan

Jangan menghapus data V1 atau mengubah query bisnis MySQL. Staging, attach dan replace dari staging, retry, serta resume masuk tahap berikutnya.
