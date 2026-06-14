\i sql/verify/00_constants.sql

-- R-04 DESVIO_TEMPORAL_GRAVE: |datahoraservidor - datahora| > 3600s (1 hour)
-- Applies to test records only (tipo_arquivo IN (:DATASET_TEMPORAL))
-- Expected: ~100,114 (±1%: 99,113–101,115)
SELECT
    'R-04 DESVIO_TEMPORAL_GRAVE' AS rule,
    COUNT(*) AS count,
    '~1805416 expected (spec 005, treino)' AS expected
FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  AND ABS(EXTRACT(EPOCH FROM (datahoraservidor - datahora))) > :DESVIO_TEMPORAL_GRAVE_S;
