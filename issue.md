# V2 Tahap 2 — Staging, validasi, attach dan replace partisi harian Outstanding

Lanjutkan #10. Muat data ke tabel penampung (staging) di schema `bronze_promas`. Setelah validasi lulus, jadikan tabel tersebut partisi harian `Outstanding_YYYYMMDD` dari `bronze_promas."Outstanding"` tanpa COPY ulang.

## Aturan per tanggal

| Kondisi | REPLACE_PARTITION=false (default) | REPLACE_PARTITION=true |
|---|---|---|
| Belum ada partisi | ATTACH | ATTACH |
| Partisi sudah berisi data | SKIP sebelum membuka MySQL | REPLACE |
| Partisi sudah ada tetapi kosong | Pasang staging tervalidasi untuk menggantikan partisi kosong | Sama |

## Pekerjaan

- [ ] Tambahkan `REPLACE_PARTITION=false` ke `.env` dan `.env.example`. Baca melalui `config.py` dan tolak nilai selain `true` atau `false`. Pertahankan `DRY_RUN` dan larangan commit hasil terbatas.
- [ ] Sesuaikan `date_control.py` dan `main.py`. Kunci tanggal sebelum memeriksa status dan pertahankan kunci sampai transaksi selesai agar dua proses tidak memuat tanggal yang sama.
- [ ] Buat `staging.py` untuk menyiapkan tabel staging bernama unik dengan 79 kolom sesuai mapping, UNIQUE gabungan `as_of_date` dan `idGadai`, serta batas tanggal yang sesuai.
- [ ] Arahkan COPY di `load.py` dan pemeriksaan di `validate.py` ke staging yang sama. Pertahankan satu SELECT utama dan streaming per 50.000 baris. Pastikan data tidak kosong, jumlah sumber dan staging sama, tanggal sesuai, dan kontrak tidak ganda.
- [ ] Di `partition.py`, periksa induk serta batas partisi sebelum mengganti. Setelah validasi lulus, lepas partisi lama jika diperlukan (DETACH), beri nama backup unik, lalu ganti nama staging dan pasang ke induk (ATTACH). Jangan menimpa backup sebelumnya.
- [ ] Jalankan pembuatan staging, COPY, validasi, dan pertukaran partisi dalam satu transaksi PostgreSQL. Verifikasi hasil melalui induk sebelum commit. Rollback saat gagal atau `DRY_RUN=true`. Pertahankan penanganan UNKNOWN jika hasil commit belum pasti.
- [ ] Perbarui README dan laporan uji. Jelaskan cara meminta replace untuk satu tanggal dan mengembalikan konfigurasi ke `false` setelah selesai.

## Pengujian dan kriteria selesai

- [ ] Tambahkan `test_staging.py` dan perbarui unit test terkait. Uji seluruh aturan tanggal, konflik proses, dan penolakan data yang tidak valid.
- [ ] Buat `integration_staging.py` dengan data sintetis dan induk uji terpisah. Uji ATTACH, SKIP, partisi kosong, REPLACE berulang, dry run, dan kegagalan setelah DETACH sebelum ATTACH.
- [ ] Verifikasi melalui koneksi kedua bahwa hanya satu partisi aktif per tanggal. Setelah replace berhasil, data baru terlihat dan backup lama tetap tersedia. Setelah rollback, keadaan awal tetap utuh.
- [ ] Pastikan tanggal lain tidak berubah dan tidak ada staging tertinggal. Penarikan tanggal baru tidak memerlukan pembuatan partisi manual.
- [ ] Jalankan `.\.venv\Scripts\python.exe -m unittest` dan `.\.venv\Scripts\python.exe integration_staging.py`.

Jangan menghapus backup V1 atau partisi lama. Retry dan resume masuk V2 Tahap 3.
