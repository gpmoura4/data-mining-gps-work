-- ============================================================================
-- build_gps_clean.sql — constrói gps.gps_clean (VIEW + tabelas pequenas de id)
-- ----------------------------------------------------------------------------
-- Estratégia disco-segura (disco a ~87%, ~30 GB livres; materializar a tabela
-- inteira copiaria ~24 GB). Em vez disso:
--   1. Para cada regra "Remover", grava apenas os id ofensores em gps.gps_clean_removed
--      (alguns milhões de bigint = dezenas de MB).
--   2. Flags "Manter com ressalva" baseadas em janela: id em tabelas pequenas;
--      flags baratas (hora/veículo) calculadas inline na view.
--   3. gps.gps_clean = VIEW = corpus menos os id removidos + colunas de flag.
--
-- OTIMIZAÇÃO: as regras de pares consecutivos (R-09, R-10, R-11) compartilham o
-- mesmo LAG/LEAD por (ordem, datahoraservidor). Em vez de 3 sorts de 139M, faz-se
-- UMA passada de window function materializada num TEMP (_consec) e 3 filtros baratos.
-- Distância via ST_DistanceSphere (esfera, rápida) — diferença irrisória vs geography.
--
-- Corpus: 'treino' (DATASET_TEMPORAL), conjunto rotulado com timestamp (leakage-safe).
--
-- EXECUÇÃO (OOM-safe; em background). O \i abaixo NÃO resolve via `docker exec`
-- (caminho do host, não do container), então prefixe as constantes e remova a linha \i:
--   { cat sql/verify/00_constants.sql; \
--     grep -vE '^\\i sql/verify/00_constants.sql' sql/clean/build_gps_clean.sql; } \
--     | docker exec -i gps_bus_postgres psql -U gps_user -d gps_bus_rio -v ON_ERROR_STOP=1 -f -
-- (Se rodar localmente com psql -f a partir da raiz do repo, o \i funciona normalmente.)
-- ============================================================================

\i sql/verify/00_constants.sql

SET work_mem = '512MB';
SET max_parallel_workers_per_gather = 0;
SET jit = off;

-- ----------------------------------------------------------------------------
-- 1. Tabela de id REMOVIDOS (regras "Remover")
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS gps.gps_clean_removed;
CREATE TABLE gps.gps_clean_removed (id bigint NOT NULL, regra text NOT NULL);

-- R-01/R-02/R-03/R-08 (baratas, sem janela)
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-01' FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL) AND (latitude IS NULL OR longitude IS NULL);
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-02' FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL) AND (latitude = 0 OR longitude = 0);
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-03' FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  AND (latitude NOT BETWEEN -23.1 AND -22.7 OR longitude NOT BETWEEN -43.8 AND -43.1);
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-08' FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL) AND velocidade > :VEL_INVALIDA_KMH;

-- R-04 DESVIO_TEMPORAL_GRAVE (barata, sem janela)
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-04' FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  AND ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > :DESVIO_TEMPORAL_GRAVE_S;

-- R-07 MUDANCA_LINHA: DEFERIDO (self-join custoso; ver catálogo / r07).

-- ----------------------------------------------------------------------------
-- 1b. Passada ÚNICA de pares consecutivos -> R-09 (remover), R-11 (remover),
--     R-10 (flag). Um sort de 139M em vez de três.
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS gps.gps_clean_flag_discrepancia;
CREATE TABLE gps.gps_clean_flag_discrepancia (id bigint NOT NULL);

CREATE TEMP TABLE _consec AS
SELECT id, velocidade,
       EXTRACT(EPOCH FROM (LEAD(datahoraservidor) OVER w - datahoraservidor)) AS dt_next,
       ST_DistanceSphere(geom, LEAD(geom) OVER w)                              AS dist_next,
       EXTRACT(EPOCH FROM (datahoraservidor - LAG(datahoraservidor) OVER w))   AS dt_prev,
       ST_DistanceSphere(LAG(geom) OVER w, geom)                               AS dist_prev
FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor);

-- R-09 VEL_IMPLICITA_IMPOSSIVEL — origem do par (next) com velocidade implícita > 40 m/s
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-09' FROM _consec
WHERE dt_next > 0 AND (dist_next / dt_next) > :VEL_IMPLICITA_MS;

-- R-11 SALTO_GEOGRAFICO — destino do par (prev) com dist > 5000m e dt < 60s
INSERT INTO gps.gps_clean_removed
SELECT id, 'R-11' FROM _consec
WHERE dist_prev > :SALTO_DIST_M AND dt_prev > 0 AND dt_prev < :SALTO_INTERVALO_S;

-- R-10 DISCREPANCIA_VEL (flag) — |velocidade - vel_implícita(next)| > 30 km/h
INSERT INTO gps.gps_clean_flag_discrepancia
SELECT id FROM _consec
WHERE dt_next > 0 AND ABS(velocidade - (dist_next / dt_next) * 3.6) > :DISCREPANCIA_VEL_KMH;

DROP TABLE _consec;  -- libera o ~5,5GB transitório antes da passada do R-13

-- ----------------------------------------------------------------------------
-- 1c. R-13 GARAGEM — sessão estacionária >30min, maioria fora da janela (1 passada)
-- ----------------------------------------------------------------------------
INSERT INTO gps.gps_clean_removed
WITH posicoes AS (
  SELECT id, ordem, datahoraservidor AS ts,
         CASE WHEN ST_DistanceSphere(geom, LAG(geom) OVER w) < :GARAGEM_RAIO_M
              THEN 1 ELSE 0 END AS parado,
         (EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
            NOT BETWEEN :HORA_INICIO_OP AND :HORA_FIM_OP - 1) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
    AND datahoraservidor IS NOT NULL AND geom IS NOT NULL
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
grupos AS (
  SELECT id, ordem, ts, off_window,
         SUM(CASE WHEN parado = 0 THEN 1 ELSE 0 END) OVER (PARTITION BY ordem ORDER BY ts) AS grp
  FROM posicoes
),
sessoes AS (
  SELECT ordem, grp, MAX(ts) - MIN(ts) AS duracao,
         AVG(CASE WHEN off_window THEN 1 ELSE 0 END) AS frac_off
  FROM grupos GROUP BY ordem, grp
)
SELECT g.id, 'R-13'
FROM grupos g
JOIN sessoes s ON g.ordem = s.ordem AND g.grp = s.grp
WHERE s.duracao > (INTERVAL '1 minute' * :GARAGEM_DURACAO_MIN) AND s.frac_off > :GARAGEM_FRAC_OFF;

CREATE INDEX ix_gps_clean_removed_id ON gps.gps_clean_removed (id);
CREATE INDEX ix_gps_clean_flag_discrepancia_id ON gps.gps_clean_flag_discrepancia (id);
ANALYZE gps.gps_clean_removed;
ANALYZE gps.gps_clean_flag_discrepancia;

-- ----------------------------------------------------------------------------
-- 2. R-06 SERVICO_NOTURNO (nível de veículo) — usado para isentar R-05 na view
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS gps.gps_clean_noturno;
CREATE TABLE gps.gps_clean_noturno (ordem text PRIMARY KEY);
INSERT INTO gps.gps_clean_noturno
WITH pings AS (
  SELECT ordem, COUNT(*) AS total,
         COUNT(*) FILTER (
           WHERE EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
                 NOT BETWEEN :HORA_INICIO_OP AND :HORA_FIM_OP - 1
         ) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  GROUP BY ordem
)
SELECT ordem FROM pings WHERE off_window::float / total > :SERVICO_NOTURNO_PCTG;
ANALYZE gps.gps_clean_noturno;

-- R-12 TUNEL: DEFERIDO. No re-baseline (spec 005) o critério do catálogo (gap 30–120s
-- + vel. implícita ≤ 40) mediu 69,9% do corpus — anomalia da amostragem temporal
-- esparsa do novo dataset. Flag não materializada; is_tunel exposto como FALSE.

-- ----------------------------------------------------------------------------
-- 3. VIEW gps.gps_clean
-- ----------------------------------------------------------------------------
DROP VIEW IF EXISTS gps.gps_clean;
CREATE VIEW gps.gps_clean AS
SELECT
    bt.*,
    (EXTRACT(HOUR FROM bt.datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
        NOT BETWEEN :HORA_INICIO_OP AND :HORA_FIM_OP - 1
     AND nt.ordem IS NULL)              AS is_fora_janela,       -- R-05 (isenta noturno)
    (nt.ordem IS NOT NULL)              AS is_noturno,           -- R-06
    (fd.id IS NOT NULL)                 AS is_discrepancia_vel,  -- R-10
    FALSE                              AS is_tunel               -- R-12 (deferido — anomalia)
FROM gps.bus_tracking bt
LEFT JOIN gps.gps_clean_noturno            nt ON nt.ordem = bt.ordem
LEFT JOIN gps.gps_clean_flag_discrepancia  fd ON fd.id    = bt.id
WHERE bt.tipo_arquivo IN (:DATASET_TEMPORAL)
  AND NOT EXISTS (SELECT 1 FROM gps.gps_clean_removed r WHERE r.id = bt.id);

-- ----------------------------------------------------------------------------
-- 4. Resumo
-- ----------------------------------------------------------------------------
SELECT regra, COUNT(*) AS removidos FROM gps.gps_clean_removed GROUP BY regra ORDER BY regra;
SELECT COUNT(*) AS total_removidos_distintos FROM (SELECT DISTINCT id FROM gps.gps_clean_removed) d;
SELECT COUNT(*) AS linhas_gps_clean FROM gps.gps_clean;
