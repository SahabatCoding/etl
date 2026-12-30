# V2 Tahap 5C — Uji penarikan Outstanding dari MySQL ke PostgreSQL produksi

Uji tabel yang disiapkan pada #17. Pastikan data satu tanggal bisa ditarik, divalidasi dan dibatalkan tanpa mengubah data tujuan. Hanya riwayat monitoring yang tetap tersimpan selama dry run.

## Persiapan

- [ ] Pilih jam sepi dan pastikan tidak ada penarikan lain yang berjalan. Dry run tetap menjalankan query MySQL produksi.
- [ ] Verifikasi host, database, schema dan struktur ketiga tabel. Jalankan `main.py` secara manual dengan `DB_ENV=production`, `APP_ENV=development`, `AS_OF_DATE=2026-12-26`, `BATCH_SIZE=50000`, `DRY_RUN=true` dan `REPLACE_PARTITION=false`. Pertahankan jadwal Windows di development.
- [ ] Catat jumlah baris, partisi, staging dan checkpoint untuk tanggal uji sebelum penarikan. Jika status SKIP, laporkan dan hentikan pengujian tanpa mengaktifkan replace. SKIP belum membuktikan penarikan berhasil.

## Uji bertahap

Lanjutkan ke langkah berikutnya hanya setelah validasi dan rollback langkah sebelumnya terkonfirmasi.

- [ ] **5C.1** — Uji maksimal 1.000 baris dengan `--limit 1000`.
- [ ] **5C.2** — Uji maksimal 50.000 baris dengan `--limit 50000`.
- [ ] **5C.3** — Uji seluruh data satu tanggal tanpa `--limit`.

## Kriteria lulus setiap dry run

- [ ] Sebelum rollback, pastikan jumlah baris sumber dan tujuan sama serta lebih dari nol, tanggal sesuai, pasangan `as_of_date` dan `idGadai` unik, serta attach partisi berhasil diverifikasi.
- [ ] Pastikan log menunjukkan `UJI PASSED` dan `ROLLED BACK`. Gunakan koneksi PostgreSQL lain untuk memastikan jumlah baris dan partisi kembali seperti semula, tanpa staging baru atau perubahan checkpoint.
- [ ] Periksa `etl_monitoring` untuk setiap eksekusi. Cocokkan tanggal, `dry_run=true`, status `SUCCESS`, jumlah baris, batch dan retry dengan log.
- [ ] Catat durasi, kecepatan, RAM puncak dan hasil verifikasi di `test_report.md` tanpa kredensial atau data nasabah. Jelaskan cara membaca hasilnya di README.
- [ ] Jika validasi gagal, rollback tidak terkonfirmasi atau status UNKNOWN, hentikan rangkaian uji dan periksa tujuan sebelum mengulang.

## 5C.4 — Commit permanen menunggu instruksi terpisah

Sampaikan hasil 5C.1–5C.3 kepada pengguna terlebih dahulu. Pembuatan dan pengerjaan issue ini tidak memberi izin untuk menyimpan data secara permanen. Hanya setelah seluruh pengujian lulus dan pengguna memberi instruksi eksplisit, jalankan penarikan penuh tanpa batas dengan `DRY_RUN=false`. Verifikasi commit, partisi, jumlah baris, keunikan dan monitoring dari koneksi terpisah. Kembalikan mode uji setelah selesai.
