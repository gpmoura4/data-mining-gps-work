\i sql/verify/00_constants.sql

-- R-12 TUNEL: GPS signal gap of 30-120s with plausible implied speed (<=40 m/s)
-- Characteristic pattern of buses transiting through tunnels
-- Window function: LAG partitioned by ordem, ordered by datahoraservidor
-- Expected: ~2,564,817 (±1%: 2,539,169–2,590,465)
WITH seq AS (
  SELECT
    id,
    EXTRACT(EPOCH FROM (
      datahoraservidor - LAG(datahoraservidor) OVER w
    )) AS gap_s,
    ST_Distance(
      LAG(geom) OVER w ::geography,
      geom::geography
    ) AS dist_m
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT
    'R-12 TUNEL' AS rule,
    COUNT(*) AS count,
    '~97510441 expected (spec 005, treino; sparse-sampling anomaly)' AS expected
FROM seq
WHERE gap_s BETWEEN 30 AND 120
  AND (dist_m / NULLIF(gap_s, 0)) <= :VEL_IMPLICITA_MS;
