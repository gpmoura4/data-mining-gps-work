\i sql/verify/00_constants.sql

-- R-07 MUDANCA_LINHA: vehicles changing line >3 times within a 2-hour rolling window
-- Note: COUNT(DISTINCT ...) OVER (...) is not supported in PostgreSQL.
-- This script uses a self-join approach instead.
-- Expected count: pending direct DB query
WITH changes AS (
  SELECT
    id,
    ordem,
    linha,
    datahoraservidor,
    LAG(linha) OVER w AS prev_linha,
    datahoraservidor - (INTERVAL '1 hour' * :MUDANCA_LINHA_JANELA_H) AS window_start
  FROM gps.bus_tracking
  WHERE tipo_arquivo IN ('full', 'sem_resposta')
  WINDOW w AS (PARTITION BY ordem ORDER BY datahoraservidor)
),
change_counts AS (
  SELECT c1.id, COUNT(*) AS n_changes
  FROM changes c1
  JOIN changes c2
    ON c1.ordem = c2.ordem
   AND c2.datahoraservidor BETWEEN c1.window_start AND c1.datahoraservidor
   AND c2.prev_linha IS DISTINCT FROM c2.linha
  GROUP BY c1.id
)
SELECT
    'R-07 MUDANCA_LINHA' AS rule,
    COUNT(*) AS count,
    'count pending EDA confirmation' AS expected
FROM change_counts
WHERE n_changes > :MUDANCA_LINHA_MAX;
