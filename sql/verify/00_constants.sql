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

-- Corpus de evidência das regras temporais (spec 005 re-baseline).
-- Baseline leakage-safe: apenas o conjunto de treino rotulado ('treino').
-- Os scripts temporais usam:  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
-- Para incluir o conjunto de teste, troque por:  '''treino'', ''testes sem resposta'''
\set DATASET_TEMPORAL      '''treino'''

-- R-13 GARAGEM (catalog amendment — source: docs/data-audit.md Seção 6.2, not the EDA notebook)
\set GARAGEM_RAIO_M        200
\set GARAGEM_DURACAO_MIN   30
\set GARAGEM_FRAC_OFF      0.5

-- Feature 006 (routes) — trajetos, pontos finais, sentido, modelo de velocidade.
-- Espelha src/routes/config.py — mantenha em sincronia.
\set TERMINAL_DWELL_MIN_S  600
\set TERMINAL_DWELL_MAX_S  1800
\set TERMINAL_RAIO_M       150
\set TERMINAL_GRID_M       200
\set ROTA_FRAC_BINS        200
\set MIN_PONTOS_ROTA       200
\set SEGMENTO_LEN_M        1000
\set MIN_AMOSTRAS_SEG      30
