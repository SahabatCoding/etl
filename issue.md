# V4 Tahap 3 — Buat schema etl_monitoring untuk job_run dan batch_run

Siapkan struktur monitoring PostgreSQL di `datamart_dev` dengan `DB_ENV=development`. Satu baris `job_run` merangkum satu eksekusi ETL. Setiap baris `batch_run` mencatat satu batch dalam satu percobaan. Saat retry, `run_id` tetap sama, `attempt_no` bertambah, dan `batch_no` kembali ke 1.

## Struktur tabel

Buat schema `etl_monitoring` dan dua tabel di dalamnya. Setiap tabel memiliki 22 kolom, terdiri dari 6 kolom khusus dan 16 kolom bersama.

| Tabel | Kolom khusus dan tipe data |
|---|---|
| `job_run` | `run_id` BIGINT otomatis (primary key), `job_name` TEXT, `as_of_date` DATE, `dry_run` BOOLEAN, `total_batch` INTEGER, `retry_count` INTEGER |
| `batch_run` | `batch_id` BIGINT otomatis (primary key), `run_id` BIGINT (foreign key ke `job_run.run_id`), `attempt_no` INTEGER, `batch_no` INTEGER, `first_id` BIGINT, `last_id` BIGINT |

| Kolom yang ada di kedua tabel | Tipe data |
|---|---|
| `start_time`, `end_time` | TIMESTAMPTZ |
| `duration_seconds` | NUMERIC |
| `ram_start_mb`, `ram_end_mb`, `ram_peak_mb` | NUMERIC |
| `source_count`, `destination_count` | BIGINT |
| `source_sum_pokok_awal`, `destination_sum_pokok_awal` | NUMERIC |
| `source_sum_saldo_pokok`, `destination_sum_saldo_pokok` | NUMERIC |
| `source_sum_saldo_bunga`, `destination_sum_saldo_bunga` | NUMERIC |
| `status`, `error_message` | TEXT |

## Aturan database

- [ ] Buat indeks pada `job_run.as_of_date` untuk pencarian berdasarkan tanggal posisi.
- [ ] Wajibkan `batch_run.run_id`, `attempt_no`, dan `batch_no` terisi. Hubungkan `batch_run.run_id` ke `job_run.run_id` melalui foreign key.
- [ ] Terapkan batasan unik pada kombinasi `(run_id, attempt_no, batch_no)`.
- [ ] Gunakan `NULL` untuk hasil yang belum tersedia agar bisa dibedakan dari nilai nol.

## Kriteria penerimaan di development

- [ ] Periksa nama, jumlah, dan tipe 22 kolom pada masing-masing tabel. Verifikasi primary key, foreign key, batasan unik, dan indeks tanggal.
- [ ] Masukkan satu job dan satu batch tanpa mengisi primary key masing-masing. Pastikan PostgreSQL menghasilkan `run_id` dan `batch_id` secara otomatis.
- [ ] Untuk job yang sama, masukkan batch 1 pada percobaan 1. Pastikan PostgreSQL menolak duplikatnya dan menerima batch 1 pada percobaan 2.
- [ ] Pastikan PostgreSQL menolak batch dengan `run_id` kosong atau yang tidak ada di `job_run`.
- [ ] Verifikasi hasil pengukuran yang belum tersedia tersimpan sebagai `NULL` dan nilai nol tersimpan sebagai nol. Catat hasil uji di `test_report.md`.

Pertahankan tabel dan histori monitoring lama selama transisi. Pengisian otomatis `job_run` dan `batch_run` oleh ETL mengikuti Tahap 4 dan 5.
