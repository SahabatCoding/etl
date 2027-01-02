# V3 Tahap 2 — Uji integrasi ETL dan view Outstanding di development

Pastikan `bronze_promas."Outstanding"` menyimpan histori harian dan view `silver_promas."Outstanding"` dari #22 menampilkan seluruh baris untuk `as_of_date` terbaru yang sudah di-commit.

## Persiapan

- [ ] Gunakan `DB_ENV=development` dan pastikan koneksi mengarah ke `datamart_dev`.
- [ ] Pilih empat tanggal uji yang belum dimuat, urut dari paling lama (A) sampai paling baru (D). Pastikan B dan C lebih baru dari tanggal terakhir di bronze. Gunakan data uji dengan beberapa baris per tanggal.

## Skenario pengujian

Jalankan skenario berikut secara berurutan. Periksa hasil dari koneksi kedua setelah setiap proses selesai.

- [ ] **Muat B.** Jalankan ETL sampai partisi terpasang dan transaksi berhasil di-commit. Pastikan B ada di bronze dan silver hanya menampilkan B.
- [ ] **Muat C.** Pastikan B dan C ada di bronze. Silver otomatis menampilkan seluruh baris C.
- [ ] **Simulasikan staging gagal untuk D.** Buat validasi staging gagal sebelum attach partition. Pastikan D tidak muncul di bronze dan silver tetap menampilkan C.
- [ ] **Muat tanggal lama A (backfill).** Pastikan A, B, dan C ada di bronze. Silver tetap menampilkan C meskipun A dimuat paling akhir.

## Kriteria penerimaan

- [ ] Pada setiap skenario, silver hanya berisi satu tanggal yang sama dengan `MAX(as_of_date)` di bronze.
- [ ] Jumlah dan isi baris silver sama persis dengan baris bronze untuk tanggal tersebut. Periksa selisih data dari kedua arah.
- [ ] Catat status ETL, tanggal yang tampil, jumlah baris, dan hasil perbandingan untuk setiap skenario tanpa menyertakan data nasabah.
