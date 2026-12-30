# V1 Tahap 5 — Penentuan dan validasi tanggal posisi Outstanding

Tentukan tanggal posisi dan periksa apakah data tanggal tersebut sudah dimuat ke tabel PostgreSQL dari #4. Hanya status READY yang boleh dilanjutkan ke Tahap 6.

## Pekerjaan

- [ ] Tambahkan `APP_ENV`, `AS_OF_DATE`, dan `TIMEZONE` ke `.env` lokal dan `.env.example`. Baca melalui `config.py`. Gunakan `Asia/Jakarta` sebagai contoh zona waktu.
- [ ] Buat `date_control.py`. Saat `development`, wajibkan `AS_OF_DATE` dalam format `YYYY-MM-DD` dan pastikan tanggal benar-benar ada di kalender.
- [ ] Saat `production`, abaikan tanggal manual. Hitung H-1 berdasarkan tanggal hari ini di zona waktu yang dikonfigurasi.
- [ ] Gunakan `EXISTS` dengan parameter tanggal untuk memeriksa `as_of_date` di `datamart_dev`, tabel `bronze_promas."Outstanding"`. Tutup koneksi meskipun pemeriksaan gagal.
- [ ] Kembalikan tanggal posisi dan status agar Tahap 6 dapat memakai tanggal yang sama untuk `@tanggalNext` dan `as_of_date`.
- [ ] Buat `test_date_control.py` untuk menguji kedua mode, pergantian tahun, tanggal tidak valid, dan semua status di bawah.

## Kriteria selesai

- [ ] **READY** jika tanggal valid dan belum ada baris untuk tanggal tersebut.
- [ ] **SKIP** jika minimal satu baris sudah ada untuk tanggal tersebut. Hentikan proses tanpa menarik ulang data.
- [ ] **FAILED** jika konfigurasi tidak valid atau pemeriksaan PostgreSQL gagal. Hentikan proses dan tampilkan penyebab tanpa kredensial.
- [ ] Semua tes lulus dan koneksi selalu ditutup.

## Batasan dan cara uji

Tahap ini hanya membaca status ketersediaan tanggal di PostgreSQL. Jangan mengakses MySQL, menjalankan query Outstanding, mengubah data, atau melakukan COPY. Gunakan simulasi untuk menguji tanggal yang sudah dimuat tanpa menambah data uji.

Dari folder proyek di Windows, jalankan `.\.venv\Scripts\python.exe -m unittest test_date_control`, lalu `.\.venv\Scripts\python.exe date_control.py` untuk memeriksa tanggal sesuai konfigurasi lokal.
