# V2 Tahap 6C — Validasi total sumber dan staging sebelum attach partition

Percepat finalisasi Outstanding dengan memakai total sumber dari #19 dan total staging dari #20. Hindari membaca ulang seluruh staging ke Python untuk menghitung SHA-256 di akhir penarikan. Pertahankan SHA-256 untuk checkpoint dan resume.

## Pemeriksaan sebelum attach atau replace

- [ ] Gunakan hasil dari penarikan, tanggal dan percobaan yang sama. Hentikan proses jika hasil belum tersedia. Jangan memakai total lama setelah retry.
- [ ] Pastikan `source_count` dan `staging_count` sama dan lebih dari nol.
- [ ] Bandingkan ketiga pasangan SUM untuk `pokokAwal`, `saldoPokok` dan `saldoBunga` dengan `Decimal`. Jika perhitungan sudah selesai dan seluruh nilai suatu kolom kosong, dua hasil `NULL` dianggap cocok. `NULL` berbeda dari nol.
- [ ] Pastikan semua baris staging memiliki `as_of_date` sesuai tanggal penarikan dan `idGadai` terisi serta unik untuk tanggal tersebut.

## Hasil proses

- [ ] Jika semua pemeriksaan lolos, lakukan attach atau replace sesuai konfigurasi. Verifikasi partisi dan commit dalam satu transaksi. Catat `SUCCESS` setelah commit terkonfirmasi.
- [ ] Jika validasi gagal, hentikan proses tanpa retry otomatis. Catat `FAILED` dan alasan yang jelas tanpa data nasabah. Partisi aktif harus tetap utuh. Pertahankan penanganan `UNKNOWN` jika hasil commit tidak pasti.
- [ ] Jalankan pemeriksaan yang sama saat dry run. Pastikan rollback tetap berjalan dan riwayat monitoring tersimpan tanpa meninggalkan data, staging atau checkpoint baru.

## Pengujian

- [ ] Uji data cocok, sumber kosong, hasil belum tersedia, selisih jumlah baris, selisih tiap nominal, desimal, nol, `NULL`, tanggal salah dan ID kosong atau ganda.
- [ ] Uji attach baru, replace berhasil dan replace gagal. Periksa dari koneksi kedua bahwa partisi lama tetap utuh saat gagal.
- [ ] Uji retry dan resume. Pastikan pemeriksaan SHA-256 untuk melanjutkan batch masih berfungsi dan finalisasi normal tidak membaca ulang seluruh staging ke Python.
- [ ] Catat durasi agregasi, validasi, attach dan total finalisasi dari batch terakhir sampai commit. Bandingkan dengan acuan 4 menit 40 detik untuk 345.725 baris pada beban sebanding. Target di bawah 1 menit perlu dibuktikan lewat pengukuran.

## Batas validasi

COUNT dan SUM memeriksa jumlah baris dan total nominal. Perubahan nama atau saldo yang tertukar antar-ID bisa tetap lolos jika totalnya sama. Jelaskan keterbatasan ini di README.
