# V2 Tahap 6B — Catat jumlah baris dan total nominal staging di etl_monitoring

Tahap 6A (#19) sudah mencatat total dari MySQL. Setelah seluruh batch selesai masuk, hitung total dari tabel staging PostgreSQL dan simpan di baris monitoring yang sama. Total sumber tetap utuh.

## Kolom baru

| Kolom di etl_monitoring | Tipe | Perhitungan di staging |
| --- | --- | --- |
| `staging_count` | BIGINT | Jumlah seluruh baris dengan `COUNT(*)` |
| `staging_sum_pokok_awal` | NUMERIC | Jumlah `pokokAwal` |
| `staging_sum_saldo_pokok` | NUMERIC | Jumlah `saldoPokok` |
| `staging_sum_saldo_bunga` | NUMERIC | Jumlah `saldoBunga` |

## Pekerjaan

- [ ] Tambahkan empat kolom pada tabel baru dan lama. Pertahankan riwayat dan biarkan nilai yang belum dihitung tetap `NULL`. Pastikan migrasi aman dijalankan ulang.
- [ ] Setelah batch terakhir dan sebelum validasi akhir serta attach, jalankan satu query untuk menghitung `COUNT(*)` dan ketiga `SUM` atas seluruh staging penarikan tersebut.
- [ ] Gunakan koneksi ETL untuk membaca staging agar data yang belum di-commit saat dry run ikut terhitung. Kirim hanya empat hasil agregasi ke Python untuk pencatatan ini.
- [ ] Gunakan koneksi monitoring terpisah untuk memperbarui baris berdasarkan ID penarikan. Saat retry, kosongkan hasil staging percobaan sebelumnya. Saat resume, hitung seluruh staging termasuk batch yang sudah tersimpan.

## Kriteria lulus

- [ ] Uji beberapa batch dengan batch terakhir tidak penuh. Cocokkan keempat hasil dengan data uji dan pastikan kolom sumber dari #19 tetap sama.
- [ ] Uji nominal desimal, nol dan `NULL`. Semua baris masuk hitungan. `SUM` mengabaikan nilai kosong dan menghasilkan `NULL` jika tidak ada nominal yang terisi.
- [ ] Uji gangguan di tengah proses, retry dan resume. Pastikan total parsial tidak tercatat sebagai hasil akhir dan tidak ada perhitungan ganda.
- [ ] Uji dry run. Pastikan hasil monitoring tetap tersimpan setelah rollback tanpa meninggalkan data, staging atau checkpoint baru.

## Batas tahap

Pertahankan validasi SHA-256 dan mekanisme attach yang berjalan sekarang. Perbandingan total sumber dengan staging sebagai syarat attach masuk Tahap 6C.
