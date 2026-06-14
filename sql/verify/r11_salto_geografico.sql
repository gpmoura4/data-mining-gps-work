\i sql/verify/00_constants.sql

-- R-11 SALTO_GEOGRAFICO: destination record of jump pairs (dist > 5000m AND interval < 60s)
-- Window function: LAG partitioned by ordem, ordered by datahoraservidor
-- Expected: ~42,276 (±1%: 41,853–42,699)
WITH seq AS (
  SELECT
    id,
    ST_Distance(
      LAG(geom) OVER w ::geography,
      geom::geography
    ) AS dist_m,
    EXTRACT(EPOCH FROM (
      datahoraservidor - LAG(datahoraservidor) OVER w
    )) AS dt_s
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT
    'R-11 SALTO_GEOGRAFICO' AS rule,
    COUNT(*) AS count,
    '~44582 expected (spec 005, treino)' AS expected
FROM seq
WHERE dist_m > :SALTO_DIST_M
  AND dt_s > 0
  AND dt_s < :SALTO_INTERVALO_S;
