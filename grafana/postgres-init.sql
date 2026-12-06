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
    other_bookings BIGINT NOT NULL CHECK (other_bookings >= 0)
);
