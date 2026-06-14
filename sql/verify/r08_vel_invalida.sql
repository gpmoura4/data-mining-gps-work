\i sql/verify/00_constants.sql

-- R-08 VEL_INVALIDA: reported velocity > 120 km/h (physically impossible for a city bus)
-- Universal rule — applies to all records regardless of tipo_arquivo
-- Expected: ~38 (±1%)
SELECT
    'R-08 VEL_INVALIDA' AS rule,
    COUNT(*) AS count,
    '~137 expected (spec 005)' AS expected
FROM gps.bus_tracking
WHERE velocidade > :VEL_INVALIDA_KMH;
