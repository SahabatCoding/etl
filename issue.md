# V1 Tahap 7 — Validasi jumlah baris, duplikasi, dan tanggal posisi Outstanding

Lanjutkan proses COPY dari #6. Pastikan jumlah baris yang dibaca dari MySQL sama dengan jumlah baris di PostgreSQL untuk tanggal posisi yang diproses. Pada tahap ini, hasil PASSED maupun FAILED tetap di-rollback.

## Pekerjaan

- [ ] Buat `validate.py` dan hubungkan dengan `load.py` serta `main.py`.
- [ ] Hitung jumlah batch dan total baris sumber dari hasil streaming. Jangan jalankan ulang query MySQL.
- [ ] Saat membaca setiap batch, periksa apakah `as_of_date` setiap baris sesuai dengan tanggal posisi dari #5.
- [ ] Setelah semua batch selesai, hitung baris di `bronze_promas."Outstanding"` untuk tanggal posisi tersebut. Gunakan koneksi dan transaksi PostgreSQL yang sama dengan COPY, sebelum rollback.
- [ ] Gunakan aturan UNIQUE gabungan `as_of_date` dan `idGadai` dari #4. Jika COPY menolak duplikat, hentikan proses dan laporkan penyebabnya tanpa menampilkan isi baris.
- [ ] Tampilkan tanggal posisi, jumlah batch, total sumber, total tujuan, selisih, hasil pemeriksaan duplikasi dan tanggal, serta status akhir. Jika proses berhenti lebih awal, tandai metrik yang belum tersedia. Jangan tampilkan data nasabah atau kredensial.

## Kriteria selesai

- [ ] PASSED hanya jika sumber tidak kosong, selisih jumlah baris nol, tidak ada duplikasi, dan semua tanggal sesuai.
- [ ] FAILED jika sumber kosong, jumlah berbeda, ada duplikasi, tanggal tidak sesuai, atau pemeriksaan gagal. Tampilkan alasannya.
- [ ] Selalu rollback dan tutup koneksi. Pastikan tidak ada data uji yang tersimpan permanen.

## Pengujian

- [ ] Tambahkan `test_validate.py` dan perbarui tes terkait. Uji semua kondisi di atas dengan simulasi, termasuk jumlah sumber dan tujuan yang sama-sama nol.
- [ ] Perbarui `integration_copy.py`. Gunakan data sintetis untuk membuktikan validasi dapat membaca hasil COPY sebelum rollback dan mendeteksi duplikasi antarbatch. Periksa dari koneksi terpisah bahwa tidak ada baris uji tersisa setelah sukses maupun gagal.

Dari folder proyek di Windows, jalankan `.\.venv\Scripts\python.exe -m unittest`, lalu `.\.venv\Scripts\python.exe integration_copy.py`. Pengujian tidak memerlukan MySQL produksi.

Commit permanen masuk Tahap 8. Pemeriksaan nominal saldo dan rumus bisnis di luar cakupan Tahap 7.
