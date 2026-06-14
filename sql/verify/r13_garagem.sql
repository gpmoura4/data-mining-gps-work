\i sql/verify/00_constants.sql

-- R-13 GARAGEM: records belonging to a prolonged stationary session (possible garage/depot)
--   that occurs predominantly outside the operational window.
--
-- A "stationary step" is a ping within GARAGEM_RAIO_M (200 m) of the previous ping for the
-- same vehicle. Consecutive stationary steps form a session; sessions longer than
-- GARAGEM_DURACAO_MIN (30 min) whose pings are MAJORITY off-window (frac_off > 0.5) are
-- classified as garage and removed.
--
-- The "majority off-window" refinement protects legitimate daytime terminal dwells (which are
-- in-window) from removal — see docs/data-audit.md Seção 6.2.
--
-- Window function: LAG partitioned by ordem, ordered by datahoraservidor.
-- Source of heuristic: docs/data-audit.md Seção 6.2 (NOT eda_data_quality.ipynb).
-- Expected: ~2,303,296 records (±1%: 2,280,263–2,326,329) — direct DB query 2026-06-11.
SET work_mem = '512MB';

WITH posicoes AS (
  SELECT
    id, ordem,
    datahoraservidor AS ts,
    CASE
      WHEN ST_Distance(geom::geography, LAG(geom) OVER w ::geography) < :GARAGEM_RAIO_M
      THEN 1 ELSE 0
    END AS parado,
    (EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
       NOT BETWEEN :HORA_INICIO_OP AND :HORA_FIM_OP - 1) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
    AND datahoraservidor IS NOT NULL
    AND geom IS NOT NULL
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
grupos AS (
  SELECT
    id, ordem, ts, off_window,
    SUM(CASE WHEN parado = 0 THEN 1 ELSE 0 END) OVER (PARTITION BY ordem ORDER BY ts) AS grp
  FROM posicoes
),
sessoes AS (
  SELECT
    ordem, grp,
    MAX(ts) - MIN(ts)                            AS duracao,
    AVG(CASE WHEN off_window THEN 1 ELSE 0 END)  AS frac_off
  FROM grupos
  GROUP BY ordem, grp
),
marcados AS (
  SELECT g.id
  FROM grupos g
  JOIN sessoes s ON g.ordem = s.ordem AND g.grp = s.grp
  WHERE s.duracao > :GARAGEM_DURACAO_MIN * INTERVAL '1 minute'
    AND s.frac_off > :GARAGEM_FRAC_OFF
)
SELECT
    'R-13 GARAGEM' AS rule,
    COUNT(*) AS count,
    '~10727632 expected (spec 005, treino)' AS expected
FROM marcados;
