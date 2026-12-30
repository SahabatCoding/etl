# V1 Tahap 4 — Pembuatan dan validasi otomatis tabel Outstanding di PostgreSQL

Gunakan hasil pemetaan #3 untuk membuat tabel `bronze_promas."Outstanding"` di database `datamart_dev` jika belum ada. Jika tabel sudah ada, periksa strukturnya tanpa mengubahnya.

## Pekerjaan

- [ ] Buat `create_table.py` menggunakan konfigurasi PostgreSQL dari `config.py`.
- [ ] Baca dan validasi `metadata/column_mapping.json` sebelum membuat tabel. Jika file hilang atau tidak valid, hentikan proses dan jelaskan penyebabnya.
- [ ] Buat 79 kolom sesuai nama, kapitalisasi, urutan, tipe data, dan aturan NULL pada mapping. Kolom `tanggalCair`, `idGadai`, dan `as_of_date` wajib terisi.
- [ ] Saat membuat tabel, tambahkan satu aturan UNIQUE gabungan pada `as_of_date` dan `idGadai`. Satu kontrak hanya boleh muncul sekali per tanggal posisi.
- [ ] Periksa struktur dan aturan UNIQUE melalui metadata PostgreSQL, baik untuk tabel baru maupun yang sudah ada. Jika berbeda, tampilkan perbedaan yang ditemukan.
- [ ] Gunakan satu transaksi. Commit setelah validasi berhasil, rollback jika gagal, dan selalu tutup koneksi.
- [ ] Buat `test_create_table.py` untuk menguji skenario berhasil dan gagal.

## Batasan

Jangan mengakses MySQL, menarik atau memuat data, menghapus atau mengubah tabel yang sudah ada, maupun membuat partition atau staging.

## Cara uji di Windows

Dari folder proyek, jalankan `.\.venv\Scripts\python.exe -m unittest test_create_table`. Setelah tes lulus, jalankan `.\.venv\Scripts\python.exe create_table.py` dua kali untuk memastikan proses aman diulang.

## Kriteria selesai

- [ ] Tabel tujuan tersedia dengan 79 kolom sesuai mapping dan aturan UNIQUE gabungan yang benar.
- [ ] Eksekusi kedua berhasil tanpa membuat ulang tabel atau menambah aturan UNIQUE ganda.
- [ ] Tes simulasi membuktikan bahwa mapping tidak valid atau struktur berbeda menghasilkan FAILED tanpa mengubah tabel lama.
- [ ] Tes simulasi membuktikan bahwa kegagalan validasi setelah pembuatan memicu rollback. Koneksi ditutup saat berhasil maupun gagal.
