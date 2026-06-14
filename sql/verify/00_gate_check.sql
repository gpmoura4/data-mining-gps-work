-- 00_gate_check.sql — pré-condição de medição do spec 005 (re-baseline).
-- Rode ANTES de qualquer script de evidência. As medições só são válidas quando:
--   1. a reingestão terminou (total estável ~174,5M)
--   2. os índices secundários foram recriados (PK + 8 secundários = 9)
-- Uso: psql "$DATABASE_URL" -f sql/verify/00_gate_check.sql

SELECT COUNT(*) AS total_registros
FROM gps.bus_tracking;

SELECT tipo_arquivo, COUNT(*) AS registros
FROM gps.bus_tracking
GROUP BY tipo_arquivo
ORDER BY tipo_arquivo;

SELECT COUNT(*) AS n_indices,
       CASE WHEN COUNT(*) >= 9 THEN 'OK: índices recriados'
            ELSE 'BLOQUEIO: faltam índices secundários — recrie com sql/03_indexes.sql' END AS gate
FROM pg_indexes
WHERE tablename = 'bus_tracking';
