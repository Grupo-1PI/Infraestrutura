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
