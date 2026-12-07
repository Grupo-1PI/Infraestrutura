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
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    unique_clients BIGINT NOT NULL CHECK (unique_clients >= 0)
);

CREATE TABLE IF NOT EXISTS public.clinic_booking_weekdays (
    period_month DATE NOT NULL,
    weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6),
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    PRIMARY KEY (period_month, weekday)
);

CREATE TABLE IF NOT EXISTS public.clinic_booking_hours (
    period_month DATE NOT NULL,
    hour SMALLINT NOT NULL CHECK (hour BETWEEN 0 AND 23),
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    completed_bookings BIGINT NOT NULL CHECK (completed_bookings >= 0),
    cancelled_bookings BIGINT NOT NULL CHECK (cancelled_bookings >= 0),
    no_show_bookings BIGINT NOT NULL CHECK (no_show_bookings >= 0),
    open_bookings BIGINT NOT NULL CHECK (open_bookings >= 0),
    PRIMARY KEY (period_month, hour)
);

CREATE TABLE IF NOT EXISTS public.clinic_booking_rooms (
    period_month DATE NOT NULL,
    room TEXT NOT NULL,
    total_bookings BIGINT NOT NULL CHECK (total_bookings >= 0),
    PRIMARY KEY (period_month, room)
);

CREATE TABLE IF NOT EXISTS public.clinic_dataset_meta (
    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
    source_files INTEGER NOT NULL CHECK (source_files >= 0),
    latest_snapshot_at TIMESTAMPTZ
);
