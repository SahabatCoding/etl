# V2 Tahap 5B — Pembuatan dan validasi tabel ETL Outstanding di PostgreSQL produksi

Lanjutkan konfigurasi dari #16. Siapkan tiga tabel kosong di database dan schema produksi yang sudah tersedia. Penarikan data MySQL dan uji ETL masuk Tahap 5C.

## Pekerjaan

- [ ] Gunakan konfigurasi `DB_ENV=production` khusus untuk proses persiapan. Verifikasi server, database, schema serta hak USAGE dan CREATE sebelum membuat tabel. Nama database dan schema development dan produksi sama, jadi periksa juga host tujuan tanpa menampilkan kredensial.
- [ ] Periksa keberadaan ketiga tabel. Buat hanya yang belum ada. Jika objek yang sudah ada tidak sesuai, laporkan perbedaannya dan hentikan proses tanpa menghapus, mengubah atau menimpa objek tersebut.
- [ ] Siapkan `Outstanding` dengan 79 kolom sesuai mapping, kunci unik gabungan `(as_of_date, "idGadai")` dan partisi `RANGE (as_of_date)`. Partisi harian akan dibuat otomatis saat penarikan.
- [ ] Siapkan `etl_monitoring` sesuai desain Tahap 4A dengan primary key `id` yang dibuat otomatis.
- [ ] Siapkan `cp_Outstanding` sesuai desain Tahap 3B dengan primary key `position`.
- [ ] Gunakan satu transaksi PostgreSQL untuk pembuatan dan validasi ketiga tabel. Periksa jenis tabel, nama dan urutan kolom, tipe data, aturan NULL, nilai default, kunci dan konfigurasi partisi. Commit setelah semua pemeriksaan lulus. Jika gagal, rollback seluruh perubahan tahap ini.

## Pengujian dan kriteria selesai

- [ ] Jalankan unit test dan uji integrasi dengan tabel sintetis terpisah. Uji kondisi tabel belum ada, sebagian sudah ada, struktur salah, serta kegagalan di tengah proses. Buktikan rollback menjaga objek dan data lama.
- [ ] Setelah commit di produksi, gunakan koneksi terpisah untuk memverifikasi struktur ketiga tabel dan memastikan tabel yang baru dibuat kosong.
- [ ] Jalankan ulang proses persiapan. Pastikan tidak ada tabel ganda atau perubahan pada struktur dan isi tabel yang sudah sesuai.
- [ ] Pastikan tabel lain, konfigurasi development dan tujuan jadwal Windows tetap sama. Jangan menjalankan ETL atau mengakses MySQL pada tahap ini.
- [ ] Tambahkan panduan persiapan dan verifikasi untuk junior programmer di README. Catat hasil pengujian di `test_report.md` tanpa kredensial atau data nasabah.
