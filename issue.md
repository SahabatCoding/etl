# V4 Tahap 1 — Hentikan penggunaan checkpoint dan gunakan satu transaksi per percobaan ETL

Simpan seluruh batch untuk satu tanggal dalam satu transaksi PostgreSQL. Setiap percobaan ETL (attempt) dimulai dari batch pertama. Data baru tersedia setelah seluruh batch lolos validasi, partisi terpasang, dan transaksi berhasil di-commit.

## Pengukuran awal di development

- [ ] Sebelum mengubah alur, ukur durasi dan penggunaan RAM puncak ETL lama untuk 1 juta baris. Catat data uji, ukuran batch, dan jumlah batch agar pengukuran V4 bisa diulang dengan kondisi yang sama.
- [ ] Simulasikan kegagalan di batch terakhir. Catat waktu yang sudah terpakai saat gagal dan waktu tambahan untuk memproses ulang dari batch pertama sampai selesai.

## Langkah pengerjaan

- [ ] Pertahankan lock tanggal dan pemeriksaan `SKIP` sebelum memuat data.
- [ ] Hentikan pembacaan dan penulisan checkpoint serta fitur resume batch. Simpan tabel checkpoint dan histori lama selama transisi.
- [ ] Gunakan satu transaksi untuk membuat staging, menyalin seluruh batch dengan COPY, memvalidasi data, lalu memasang atau mengganti partisi (attach atau replace). Lakukan commit sekali setelah semua langkah berhasil.
- [ ] Jika proses gagal sebelum commit atau `DRY_RUN=true`, lakukan rollback seluruh transaksi data. Pertahankan monitoring lama melalui koneksi terpisah agar riwayat proses tetap tercatat.

## Kriteria penerimaan

Gunakan beberapa batch di development. Periksa hasil dari koneksi PostgreSQL kedua.

- [ ] Selama pemuatan, data parsial tidak terlihat di tabel induk. Setelah commit, semua baris dari seluruh batch tersedia dan jumlahnya sesuai sumber.
- [ ] Jika validasi setelah batch terakhir gagal, seluruh perubahan data dibatalkan. Pada skenario replace, partisi lama tetap utuh.
- [ ] Dry run membatalkan seluruh perubahan data, termasuk staging dan perubahan partisi. Riwayat monitoring tetap tersedia.
- [ ] ETL berhasil saat tabel checkpoint tidak tersedia di lingkungan uji terisolasi. Jika ada checkpoint lama, ETL tetap mulai dari batch pertama dan isi checkpoint lama tetap utuh.
- [ ] Catat hasil pengujian dan pengukuran awal di `test_report.md` tanpa data nasabah.

Aturan retry otomatis dibahas di V4 Tahap 2. Pembersihan kode dan tabel lama dijadwalkan pada Tahap 10.
