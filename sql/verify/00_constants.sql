-- Verification constants for GPS data cleaning rules
-- Source: eda_data_quality.ipynb Seção 0 constants
-- Usage: \i sql/verify/00_constants.sql  (must be run via psql, not copy-paste)

\set VEL_INVALIDA_KMH      120
\set VEL_IMPLICITA_MS      40
\set SALTO_DIST_M          5000
\set SALTO_INTERVALO_S     60
\set DESVIO_TEMPORAL_GRAVE_S  3600
\set DISCREPANCIA_VEL_KMH  30
\set MUDANCA_LINHA_MAX      3
\set MUDANCA_LINHA_JANELA_H 2
\set HORA_INICIO_OP        8
\set HORA_FIM_OP           22
\set SERVICO_NOTURNO_PCTG  0.30

-- R-13 GARAGEM (catalog amendment — source: docs/data-audit.md Seção 6.2, not the EDA notebook)
\set GARAGEM_RAIO_M        200
\set GARAGEM_DURACAO_MIN   30
\set GARAGEM_FRAC_OFF      0.5
