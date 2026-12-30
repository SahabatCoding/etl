# V2 Tahap 3A — Retry otomatis saat ETL Outstanding mengalami gangguan sementara

Lanjutkan alur staging dan partisi dari #11. Jika terjadi gangguan sementara, ulangi penarikan tanggal yang sama dari batch pertama. Pertahankan satu transaksi PostgreSQL per tanggal untuk setiap percobaan.

## Pekerjaan

- [ ] Tambahkan `RETRY_ENABLED=true`, `MAX_RETRIES=3`, dan `RETRY_DELAY=30` ke `.env` dan `.env.example`. Validasi di `config.py`. Jeda awal dihitung dalam detik.
- [ ] Buat `retry.py` untuk membatasi percobaan ulang dan menggandakan jeda setiap kali. Dengan konfigurasi di atas, ada satu percobaan awal dan maksimal tiga retry setelah 30, 60, dan 120 detik.
- [ ] Sesuaikan `main.py` dan `load.py` agar jenis gangguan dan hasil transaksi bisa diperiksa sebelum memutuskan retry.
- [ ] Tutup koneksi dan lepaskan kunci sebelum menunggu. Pada setiap retry, buka koneksi baru, kunci kembali tanggal yang sama, dan periksa ulang statusnya sebelum membuka MySQL.
- [ ] Catat tanggal posisi, nomor percobaan, alasan, waktu tunggu, dan status akhir tanpa menampilkan kredensial atau data nasabah.

## Kapan boleh mengulang?

- [ ] Retry hanya untuk gangguan sementara seperti koneksi terputus, timeout jaringan, atau deadlock, dan hanya jika transaksi belum dimulai atau rollback sudah dikonfirmasi.
- [ ] Hentikan proses jika konfigurasi, autentikasi, struktur kolom, atau validasi data gagal. Jangan ulangi duplikasi, SKIP, interupsi pengguna, atau error yang belum dikenali.
- [ ] Jika rollback tidak terkonfirmasi atau hasil commit UNKNOWN, jangan retry. Untuk UNKNOWN, minta pemeriksaan data tujuan sebelum menjalankan ulang.

## Pengujian dan kriteria selesai

- [ ] Buat `test_retry.py` dan perbarui tes terkait. Simulasikan waktu tunggu dan gangguan tanpa mengakses MySQL produksi.
- [ ] Buktikan proses bisa pulih setelah gangguan sementara, berhenti setelah batas retry tercapai, dan hanya mencoba sekali saat retry dinonaktifkan.
- [ ] Uji kegagalan di tengah batch. Pastikan percobaan berikutnya dimulai dari batch pertama, tanpa data ganda atau staging tertinggal. Partisi lama tetap utuh jika proses gagal.
- [ ] Uji kondisi yang melarang retry. Pastikan `DRY_RUN` tetap tidak menyimpan perubahan dan hasil terbatas tidak bisa di-commit.
- [ ] Jalankan `.\.venv\Scripts\python.exe -m unittest` dan uji integrasi dengan data sintetis pada tabel terpisah. Perbarui README dan laporan pengujian.

Resume batch dan checkpoint masuk Tahap 3B setelah Tahap 3A lulus pengujian.
