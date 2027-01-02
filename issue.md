# V4 Tahap 2 — Ulangi ETL dari batch pertama setelah gangguan sementara

Setelah perubahan transaksi di #25, pastikan ETL dapat mengulang satu tanggal dengan aman. Setiap percobaan (attempt) memakai satu transaksi data PostgreSQL. Hasil percobaan yang dibatalkan tidak boleh ikut dihitung.

## Aturan retry

- [ ] Gunakan mekanisme retry yang sudah ada. Ulangi hanya untuk gangguan sementara jika transaksi belum dimulai atau PostgreSQL sudah mengonfirmasi rollback.
- [ ] Ikuti `RETRY_ENABLED`, `MAX_RETRIES`, dan jeda bertahap berdasarkan `RETRY_DELAY` di `.env`. Hentikan proses saat batas retry habis.
- [ ] Pada setiap retry, ambil kembali lock tanggal dan periksa ulang data tujuan sebelum membuka sumber. Jika hasilnya `SKIP`, hentikan penarikan untuk tanggal tersebut.
- [ ] Pertahankan identitas run yang sama. Naikkan nomor percobaan, mulai dari batch 1, dan hitung ulang jumlah baris serta total nominal dari nol.
- [ ] Hentikan proses jika validasi gagal atau rollback tidak terkonfirmasi. Jika hasil commit tidak pasti, catat `UNKNOWN`, hentikan retry otomatis, dan periksa data tujuan sebelum menjalankan ulang.

## Pengujian di development

Gunakan `DB_ENV=development`, tabel uji terpisah di `datamart_dev`, dan data sintetis yang sama dengan #25 (20 batch × 50.000 baris).

- [ ] Simulasikan koneksi sumber terputus saat membaca batch 10 pada percobaan pertama. Pastikan rollback terkonfirmasi sebelum retry. Periksa dari koneksi kedua bahwa data percobaan pertama tidak muncul di tabel induk.
- [ ] Pastikan percobaan kedua membaca ulang batch 1 sampai 20, lolos validasi, dan berhasil commit. Monitoring mencatat satu run dengan satu retry.
- [ ] Cocokkan 1.000.000 baris dan total `pokokAwal`, `saldoPokok`, serta `saldoBunga` dengan sumber. Pastikan kombinasi `as_of_date` dan `idGadai` tidak ganda.
- [ ] Uji gangguan sebelum transaksi dan skenario tanggal sudah terisi saat menunggu retry. Pastikan pemeriksaan ulang menghasilkan `SKIP` jika replace dinonaktifkan.
- [ ] Uji validasi gagal, rollback tidak terkonfirmasi, batas retry habis, dan commit `UNKNOWN`. Pastikan tidak ada percobaan tambahan setelah kondisi berhenti tercapai.
- [ ] Catat hasil pengujian di `test_report.md` tanpa data nasabah.
