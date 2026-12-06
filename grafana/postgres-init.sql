CREATE TABLE IF NOT EXISTS public.censo_pns_gold (
    faixa_etaria TEXT PRIMARY KEY,
    populacao_sao_caetano BIGINT NOT NULL CHECK (populacao_sao_caetano >= 0),
    prevalencia_dor_cronica_sp_pct NUMERIC(5, 2)
        CHECK (
            prevalencia_dor_cronica_sp_pct IS NULL
            OR prevalencia_dor_cronica_sp_pct BETWEEN 0 AND 100
        ),
    estimativa_pessoas_com_dor BIGINT
        CHECK (estimativa_pessoas_com_dor IS NULL OR estimativa_pessoas_com_dor >= 0)
);

CREATE TABLE IF NOT EXISTS public.clinic_booking_monthly (
    period_month DATE PRIMARY KEY,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    other_bookings BIGINT NOT NULL CHECK (other_bookings >= 0),
    service_revenue NUMERIC(14, 2) NOT NULL,
    average_duration_minutes NUMERIC(10, 2)
        CHECK (average_duration_minutes IS NULL OR average_duration_minutes >= 0)
);

CREATE TABLE IF NOT EXISTS public.clinic_services (
    period_month DATE NOT NULL,
    service_name TEXT NOT NULL,
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    total_revenue NUMERIC(14, 2) NOT NULL,
    average_revenue NUMERIC(14, 2) NOT NULL,
    PRIMARY KEY (period_month, service_name)
);

CREATE TABLE IF NOT EXISTS public.clinic_peak_hours (
    period_month DATE NOT NULL,
    weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    hour SMALLINT NOT NULL CHECK (hour BETWEEN 0 AND 23),
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    PRIMARY KEY (period_month, weekday, hour)
);

CREATE TABLE IF NOT EXISTS public.clinic_statuses (
    period_month DATE NOT NULL,
    status_name TEXT NOT NULL,
    booking_count BIGINT NOT NULL CHECK (booking_count >= 0),
    PRIMARY KEY (period_month, status_name)
);

CREATE TABLE IF NOT EXISTS public.clinic_dataset_status (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    generated_at TIMESTAMPTZ NOT NULL,
    coverage_start DATE,
    coverage_end DATE,
    total_appointments BIGINT NOT NULL CHECK (total_appointments >= 0)
);
