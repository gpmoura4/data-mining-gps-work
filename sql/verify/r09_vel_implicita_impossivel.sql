\i sql/verify/00_constants.sql

-- R-09 VEL_IMPLICITA_IMPOSSIVEL: implied velocity to next ping > 40 m/s (144 km/h)
-- Window function: LEAD partitioned by ordem, ordered by datahoraservidor
-- Expected: ~1,250,619 (±1%: 1,238,113–1,263,125)
WITH seq AS (
  SELECT
    id,
    ST_Distance(
      geom::geography,
      LEAD(geom) OVER w ::geography
    ) AS dist_m,
    EXTRACT(EPOCH FROM (
      LEAD(datahoraservidor) OVER w - datahoraservidor
    )) AS dt_s
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
)
SELECT
    'R-09 VEL_IMPLICITA_IMPOSSIVEL' AS rule,
    COUNT(*) AS count,
    '~3582270 expected (spec 005, treino)' AS expected
FROM seq
WHERE dt_s > 0
  AND (dist_m / dt_s) > :VEL_IMPLICITA_MS;
