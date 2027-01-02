# V3 Tahap 1 — Buat view Outstanding untuk tanggal terbaru di silver

Pengguna laporan perlu melihat seluruh data Outstanding untuk tanggal terbaru yang sudah tersedia di bronze. Histori harian tetap tersimpan di `bronze_promas."Outstanding"`.

## Langkah pengerjaan

- [ ] Buat view PostgreSQL `silver_promas."Outstanding"` yang membaca tabel induk `bronze_promas."Outstanding"`.
- [ ] Cari tanggal terbesar dengan `MAX(as_of_date)` dari seluruh data di tabel induk.
- [ ] Tampilkan semua kolom dan semua baris yang memiliki `as_of_date` sama dengan tanggal tersebut.

## Kriteria penerimaan

- [ ] Jika bronze kosong, view menghasilkan nol baris.
- [ ] Jika bronze berisi data 10 dan 11 Januari, silver hanya menampilkan data 11 Januari. Jumlah barisnya sama dengan jumlah baris tanggal 11 Januari di bronze.
- [ ] Setelah ETL memasang partisi 12 Januari dan berhasil melakukan commit, pembacaan berikutnya otomatis menampilkan data 12 Januari tanpa membuat ulang view.
- [ ] Jika ETL gagal sebelum commit atau memuat ulang tanggal yang lebih lama, silver tetap menampilkan tanggal terbaru yang tersedia di bronze.

Pengujian integrasi di development dilakukan pada V3 Tahap 2.
