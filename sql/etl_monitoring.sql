CREATE SCHEMA IF NOT EXISTS etl_monitoring;

CREATE TABLE IF NOT EXISTS etl_monitoring.job_run (
    run_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_name TEXT NOT NULL,
    as_of_date DATE NOT NULL,
    dry_run BOOLEAN NOT NULL,
    total_batch INTEGER,
    retry_count INTEGER,
    start_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    end_time TIMESTAMPTZ,
    duration_seconds NUMERIC,
    ram_start_mb NUMERIC,
    ram_end_mb NUMERIC,
    ram_peak_mb NUMERIC,
    source_count BIGINT,
    destination_count BIGINT,
    source_sum_pokok_awal NUMERIC,
    destination_sum_pokok_awal NUMERIC,
    source_sum_saldo_pokok NUMERIC,
    destination_sum_saldo_pokok NUMERIC,
    source_sum_saldo_bunga NUMERIC,
    destination_sum_saldo_bunga NUMERIC,
    status TEXT NOT NULL,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS job_run_as_of_date_idx ON etl_monitoring.job_run (as_of_date);

CREATE TABLE IF NOT EXISTS etl_monitoring.batch_run (
    batch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id BIGINT NOT NULL REFERENCES etl_monitoring.job_run (run_id),
    attempt_no INTEGER NOT NULL,
    batch_no INTEGER NOT NULL,
    first_id BIGINT,
    last_id BIGINT,
    start_time TIMESTAMPTZ NOT NULL DEFAULT now(),
    end_time TIMESTAMPTZ,
    duration_seconds NUMERIC,
    ram_start_mb NUMERIC,
    ram_end_mb NUMERIC,
    ram_peak_mb NUMERIC,
    source_count BIGINT,
    destination_count BIGINT,
    source_sum_pokok_awal NUMERIC,
    destination_sum_pokok_awal NUMERIC,
    source_sum_saldo_pokok NUMERIC,
    destination_sum_saldo_pokok NUMERIC,
    source_sum_saldo_bunga NUMERIC,
    destination_sum_saldo_bunga NUMERIC,
    status TEXT NOT NULL,
    error_message TEXT,
    UNIQUE (run_id, attempt_no, batch_no)
);
