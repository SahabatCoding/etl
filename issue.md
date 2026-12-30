# V1 Tahap 8 — Commit dan rollback PostgreSQL per tanggal posisi

Simpan seluruh batch untuk satu tanggal posisi dalam satu transaksi. Gunakan hasil validasi #7 untuk menentukan apakah data boleh disimpan permanen.

## Pekerjaan

- [ ] Tambahkan `DRY_RUN=true` ke `.env` lokal dan `.env.example`. Di `config.py`, gunakan mode uji jika variabel belum diatur. Tolak nilai selain `true` atau `false` sebelum penarikan dimulai.
- [ ] Di `load.py`, pertahankan `autocommit=False`. Jalankan semua COPY dan validasi pada koneksi PostgreSQL yang sama. Jangan commit per batch.
- [ ] Di `main.py`, tampilkan tanggal posisi, mode, hasil validasi, status transaksi, dan status akhir ETL tanpa mencetak kredensial atau data nasabah.
- [ ] Tutup semua cursor dan koneksi saat proses berhasil, gagal, atau dihentikan.

## Kriteria selesai

- [ ] Jika tanggal sudah dimuat, pertahankan status SKIP dan jangan jalankan penarikan.
- [ ] Jika validasi PASSED dan `DRY_RUN=false`, commit tepat satu kali. Tampilkan COMMITTED dan SUCCESS hanya setelah PostgreSQL mengonfirmasi commit.
- [ ] Jika validasi PASSED dan `DRY_RUN=true`, lakukan rollback. Tampilkan hasil uji dan jelaskan bahwa data tidak disimpan.
- [ ] Jika streaming, COPY, atau validasi gagal, batalkan seluruh transaksi tanggal tersebut dan tampilkan FAILED. Jika proses dihentikan sebelum commit, lakukan rollback juga. Tampilkan ROLLED BACK hanya jika rollback berhasil.
- [ ] Jika koneksi terputus saat commit dan hasilnya belum diketahui, tampilkan UNKNOWN. Jangan mengulang otomatis. Minta pemeriksaan data tanggal tersebut sebelum penarikan ulang.
- [ ] Data tanggal lain tetap utuh.

## Pengujian

- [ ] Perbarui unit test untuk kedua mode, konfigurasi tidak valid, kegagalan di tengah batch, validasi gagal, interupsi, serta commit yang hasilnya tidak diketahui.
- [ ] Perbarui `integration_copy.py` menggunakan data sintetis di tabel uji terpisah. Pastikan COPY dan validasi sama-sama mengarah ke tabel uji. Jangan menulis ke `bronze_promas."Outstanding"` atau mengakses MySQL produksi.
- [ ] Verifikasi dari koneksi kedua bahwa semua baris tersimpan setelah commit, tidak ada baris baru setelah rollback, dan data pembanding dari tanggal lain tetap utuh.

Dari folder proyek di Windows, jalankan `.\.venv\Scripts\python.exe -m unittest`, lalu `.\.venv\Scripts\python.exe integration_copy.py`.
