# V1 Tahap 9 — Pengujian menyeluruh ETL Outstanding dari MySQL ke PostgreSQL

Uji alur V1 dari pemeriksaan tanggal hingga penyimpanan di `datamart_dev`, tabel `bronze_promas."Outstanding"`. Gunakan mekanisme transaksi dari #8. Lanjutkan ke langkah berikutnya hanya setelah langkah sebelumnya lulus.

## Urutan pengujian

- [ ] **9.1** Jalankan seluruh unit test dengan `.\.venv\Scripts\python.exe -m unittest`.
- [ ] **9.2** Jalankan `.\.venv\Scripts\python.exe integration_copy.py` dengan data sintetis di tabel terpisah. Verifikasi commit, rollback, dan data tanggal lain melalui koneksi kedua.
- [ ] **9.3** Pilih tanggal posisi yang berstatus READY. Siapkan pembatas jumlah hasil khusus pengujian dan tarik maksimal 1.000 baris dari MySQL produksi dengan `DRY_RUN=true`.
- [ ] **9.4** Uji satu batch penuh 50.000 baris dengan `DRY_RUN=true`. Ukuran batch mengatur jumlah baris sekali baca. Gunakan pembatas hasil untuk menghentikan uji setelah satu batch.
- [ ] **9.5** Lepas pembatas hasil. Tarik seluruh data tanggal yang sama dengan `DRY_RUN=true`. Verifikasi dari koneksi kedua bahwa setiap dry run tidak meninggalkan baris baru.
- [ ] **9.6** Setelah uji penuh lulus, jalankan ulang tanpa pembatas dengan `DRY_RUN=false`. Commit satu kali setelah validasi PASSED. Verifikasi jumlah baris tersimpan melalui koneksi kedua.
- [ ] **9.7** Jalankan ulang untuk tanggal yang sudah tersimpan. Pastikan status SKIP muncul sebelum query MySQL dijalankan dan jumlah baris tetap sama.

## Kriteria keberhasilan

- [ ] Setiap penarikan menjalankan SELECT utama satu kali dan mentransfer 79 kolom sesuai mapping. Proses seluruh batch, termasuk batch terakhir yang lebih kecil.
- [ ] Jumlah baris sumber yang dibaca sama dengan jumlah tujuan untuk tanggal tersebut dan lebih dari nol. Tidak ada tanggal salah atau duplikasi kombinasi `as_of_date` dan `idGadai`.
- [ ] Bedakan hasil validasi dari status transaksi. Jika hasil commit UNKNOWN, hentikan proses dan periksa data tujuan sebelum mencoba lagi.
- [ ] Catat hasil tiap langkah di `test_report.md`, termasuk tanggal posisi, mode, jumlah batch dan baris, waktu tunggu query, durasi per batch dan total, baris per detik, penggunaan RAM Python, serta status transaksi.
- [ ] Lengkapi `README.md` dengan panduan instalasi, konfigurasi, cara menjalankan ETL, serta arti status dan mode transaksi.

## Catatan operasional

Jadwalkan pengujian produksi saat aktivitas rendah. Dry run tetap menjalankan query dan COPY. Pembatasan hasil belum tentu mengurangi beban JOIN dan GROUP BY. Jangan izinkan commit untuk hasil yang dibatasi. Jangan mencatat kredensial atau data pribadi nasabah dalam log dan laporan.

Jika laporan bisnis pembanding tersedia, rekonsiliasi total `saldoPokok`, `saldoBunga`, dan `saldoPokokReal` untuk tanggal yang sama. Catat jika angka tersebut belum dapat diverifikasi.
