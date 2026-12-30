# V2 Tahap 3B — Resume batch dan checkpoint ETL Outstanding

Lanjutkan retry otomatis dari #12. Jika batch 4 terputus setelah 3 batch masing-masing 50.000 baris berhasil disimpan, pertahankan 150.000 baris di staging. Lanjutkan dari batch 4 hanya jika sumber dan checkpoint masih valid.

## Pekerjaan

- [ ] Buat tabel checkpoint PostgreSQL untuk mencatat tanggal posisi, identitas staging, batch terakhir, `idGadai` terakhir, total baris, status dan identitas versi data sumber.
- [ ] Pertahankan kunci tanggal selama proses aktif, termasuk saat commit antarbatch. Setelah koneksi terputus, ambil kembali kunci dan periksa status tanggal sebelum membuka MySQL.
- [ ] Simpan setiap batch ke staging dan perbarui checkpoint dalam satu transaksi. Jika batch gagal, rollback keduanya untuk batch tersebut.
- [ ] Urutkan hasil MySQL berdasarkan `idGadai` secara konsisten. Saat resume, ambil baris setelah `idGadai` terakhir yang berhasil disimpan. Pertahankan hasil dan rumus query asli.
- [ ] Setelah seluruh batch selesai, validasi total baris, tanggal dan keunikan data. Lakukan attach atau replace dan selesaikan checkpoint dalam satu transaksi. Pertahankan partisi lama sampai transaksi berhasil.

## Kapan boleh melanjutkan?

- [ ] Saat retry atau program dijalankan kembali, cocokkan checkpoint dengan isi staging dan pastikan data sumber masih berasal dari versi yang sama. Dokumentasikan cara membuktikannya. Jumlah baris dan ID terakhir saja tidak cukup.
- [ ] Jika sumber berubah, versinya tidak bisa dipastikan, atau checkpoint dan staging tidak cocok, mulai ulang tanggal tersebut dari batch pertama dengan staging bersih.
- [ ] Pertahankan batas dan jeda retry dari #12. Jangan lanjut otomatis jika validasi gagal, rollback tidak terkonfirmasi atau hasil commit `UNKNOWN`. Untuk `UNKNOWN`, minta pemeriksaan tujuan dan checkpoint terlebih dahulu.
- [ ] Pastikan `DRY_RUN` tidak meninggalkan data atau checkpoint permanen dan tidak mengubah progres penarikan sebelumnya. Tetap tolak `--limit` dalam mode commit.

## Pengujian dan kriteria selesai

- [ ] Simulasikan gangguan di tengah batch 4 dan setelah commit batch 3. Uji retry otomatis dan restart program. Hasil akhir harus sama dengan penarikan penuh tanpa baris hilang atau ganda.
- [ ] Uji perubahan data sumber meski jumlah baris tetap, versi sumber yang tidak tersedia, dan checkpoint yang tidak sesuai. Pastikan proses mengulang dari awal.
- [ ] Uji dua proses untuk tanggal yang sama, kegagalan replace, commit `UNKNOWN`, SKIP dan dry run. Pastikan partisi lama tetap utuh saat gagal dan tidak ada staging atau checkpoint aktif tersisa setelah sukses.
- [ ] Jalankan unit test dan uji integrasi PostgreSQL memakai data sintetis pada tabel terpisah tanpa mengakses MySQL produksi. Perbarui README dan laporan pengujian.
