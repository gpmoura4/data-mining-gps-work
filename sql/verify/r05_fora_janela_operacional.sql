\i sql/verify/00_constants.sql

-- R-05 FORA_JANELA_OPERACIONAL: pings outside 08:00-22:00 BRT
-- Applies to test records only; noturno vehicles (R-06) should be excluded in final cleaning
-- Expected: ~12,899,857 (±1%: 12,770,858–13,028,856)
SELECT
    'R-05 FORA_JANELA_OPERACIONAL' AS rule,
    COUNT(*) AS count,
    '~40063293 expected (spec 005, treino; includes noturno vehicles)' AS expected
FROM gps.bus_tracking
WHERE tipo_arquivo IN (:DATASET_TEMPORAL)
  AND EXTRACT(HOUR FROM datahoraservidor AT TIME ZONE 'America/Sao_Paulo')
      NOT BETWEEN :HORA_INICIO_OP AND (:HORA_FIM_OP - 1);
