# V2 Tahap 6A — Catat jumlah baris dan total nominal sumber per batch di etl_monitoring

Hitung total dari data MySQL yang sedang dibaca. Setelah setiap batch selesai, perbarui satu catatan penarikan di PostgreSQL dengan total dari batch pertama sampai batch terbaru.

Contoh jika batch pertama berisi 50.000 baris dengan saldo pokok Rp100 miliar dan batch kedua berisi 50.000 baris dengan saldo pokok Rp120 miliar, catatan yang sama harus menunjukkan 100.000 baris dan Rp220 miliar.

## Perubahan

- [ ] Tambahkan kolom berikut pada tabel `etl_monitoring` baru dan yang sudah ada. Pertahankan riwayat lama dan bedakan total yang belum dihitung dari nilai nol.

| Kolom | Tipe PostgreSQL | Isi |
| --- | --- | --- |
| `source_count` | BIGINT | Jumlah baris sumber |
| `source_sum_pokok_awal` | NUMERIC | Total `pokokAwal` |
| `source_sum_saldo_pokok` | NUMERIC | Total `saldoPokok` |
| `source_sum_saldo_bunga` | NUMERIC | Total `saldoBunga` |

- [ ] Hitung sambil membaca batch 50.000 baris tanpa query tambahan ke MySQL. Gunakan `Decimal` dan ikuti aturan PostgreSQL untuk `COUNT(*)` dan `SUM` saat ada nilai `NULL`.
- [ ] Perbarui keempat total bersama progres batch pada catatan yang sama, termasuk saat dry run. Jangan mengubah arti `total_rows` dan `total_batch`.
- [ ] Saat retry atau resume, pastikan setiap baris hanya dihitung sekali, termasuk batch yang sudah tersimpan sebelum proses terhenti.

## Kriteria lulus

- [ ] Uji beberapa batch, termasuk batch terakhir yang tidak penuh, nominal desimal, nol dan `NULL`. Cocokkan keempat nilai setelah setiap batch dengan hasil yang diharapkan.
- [ ] Simulasikan kegagalan di tengah proses. Pastikan total akhir setelah retry atau resume sama dengan penarikan tanpa gangguan.
- [ ] Pastikan dry run menyimpan riwayat monitoring tanpa meninggalkan data atau checkpoint permanen.

## Batas tahap

Pertahankan validasi SHA-256 dan mekanisme attach yang berjalan sekarang. Penghitungan total staging masuk Tahap 6B. Perbandingan total sumber dan staging sebelum attach masuk Tahap 6C.
