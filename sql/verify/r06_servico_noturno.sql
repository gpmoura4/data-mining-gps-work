\i sql/verify/00_constants.sql

-- R-06 SERVICO_NOTURNO: vehicles where >30% of pings fall outside 08:00-22:00 BRT
-- Returns vehicle IDs (ordens), not record counts
-- Expected: ~448 distinct ordens (±5%: 425–470)
WITH pings AS (
  SELECT
    ordem,
    COUNT(*) AS total,
    COUNT(*) FILTER (
      WHERE EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
            NOT BETWEEN :HORA_INICIO_OP AND (:HORA_FIM_OP - 1)
    ) AS off_window
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  GROUP BY ordem
)
SELECT
    'R-06 SERVICO_NOTURNO vehicles' AS rule,
    COUNT(*) AS vehicle_count,
    '~1728 ordens expected (spec 005, treino)' AS expected
FROM pings
WHERE off_window::float / total > :SERVICO_NOTURNO_PCTG;
