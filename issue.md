# V1 Tahap 6 — Penarikan Outstanding per batch dari MySQL dan COPY ke PostgreSQL

Jalankan query utama sekali per tanggal posisi. Baca hasilnya bertahap dan kirim langsung ke `datamart_dev`, tabel `bronze_promas."Outstanding"`. Estimasi volume harian 1 juta baris.

## Pekerjaan

- [ ] Tambahkan `BATCH_SIZE=50000` dan `MYSQL_READ_TIMEOUT=3600` (detik) ke `.env` lokal dan `.env.example`. Validasi keduanya sebagai bilangan bulat positif di `config.py`.
- [ ] Di `main.py`, gunakan hasil pemeriksaan tanggal dari #5. Hanya READY yang boleh membuka koneksi MySQL. Hentikan proses jika SKIP atau FAILED.
- [ ] Di `sql/outstanding.sql`, ganti tanggal statis dengan parameter. Gunakan tanggal yang sama untuk `@tanggalNext` dan `as_of_date`. Pertahankan logika bisnis dan pastikan pemetaan Tahap 3 tetap berfungsi.
- [ ] Di `extract.py`, gunakan streaming cursor PyMySQL untuk membaca hasil SELECT per batch tanpa menampung seluruh hasil di RAM. Proses juga batch terakhir yang lebih kecil.
- [ ] Sebelum COPY, cocokkan jumlah, nama, kapitalisasi, dan urutan 79 kolom hasil SELECT dengan `metadata/column_mapping.json`. Hentikan proses jika berbeda.
- [ ] Di `load.py`, gunakan COPY melalui psycopg 3 dengan daftar kolom eksplisit. Gunakan satu transaksi PostgreSQL per tanggal dan nonaktifkan autocommit.
- [ ] Tampilkan tanggal posisi, nomor batch, jumlah baris per batch, total sementara, durasi, dan hasil akhir. Jangan tampilkan data nasabah atau kredensial, termasuk saat terjadi error.
- [ ] Tutup semua cursor dan koneksi saat proses berhasil, gagal, atau dihentikan.

## Batas Tahap 6

Selama pengujian, lakukan **rollback** setelah seluruh batch selesai maupun saat gagal. Jangan commit per batch atau menyimpan data permanen. Validasi jumlah baris dan duplikasi masuk Tahap 7. Commit setelah validasi masuk Tahap 8. Jangan gunakan CSV sementara, staging, retry, atau resume.

## Pengujian dan kriteria selesai

- [ ] Buat `test_extract.py` dan `test_load.py`. Jalankan `.\.venv\Scripts\python.exe -m unittest` dari folder proyek. Unit test menggunakan simulasi tanpa koneksi produksi.
- [ ] Buktikan SKIP dan FAILED tidak menjalankan query MySQL. Untuk READY, SELECT utama hanya dijalankan sekali meskipun ada beberapa batch.
- [ ] Uji hasil kosong, batch penuh, batch terakhir lebih kecil, dan urutan kolom yang salah. Contoh 100.001 baris menghasilkan batch 50.000, 50.000, dan 1.
- [ ] Uji COPY dengan data sintetis di PostgreSQL. Pastikan rollback tidak menyisakan baris uji, termasuk saat proses gagal di tengah batch.
- [ ] Pastikan log membedakan COPY yang selesai lalu di-rollback dari data yang tersimpan permanen.
