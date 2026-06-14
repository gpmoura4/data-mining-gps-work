\i sql/verify/00_constants.sql

-- R-10 DISCREPANCIA_VEL: |reported velocity - implied velocity| > 30 km/h
-- Window function: LEAD partitioned by ordem, ordered by datahoraservidor
-- Expected: ~2,872,444 (±1%: 2,843,720–2,901,168)
WITH seq AS (
  SELECT
    id,
    velocidade,
    ST_Distance(
      geom::geography,
      LEAD(geom) OVER w ::geography
    ) / NULLIF(
      EXTRACT(EPOCH FROM (
        LEAD(datahoraservidor) OVER w - datahoraservidor
      )), 0
    ) * 3.6 AS vel_implicita_kmh
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT
    'R-10 DISCREPANCIA_VEL' AS rule,
    COUNT(*) AS count,
    '~8144819 expected (spec 005, treino)' AS expected
FROM seq
WHERE ABS(velocidade - vel_implicita_kmh) > :DISCREPANCIA_VEL_KMH;
