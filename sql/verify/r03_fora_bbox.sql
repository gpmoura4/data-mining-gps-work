\i sql/verify/00_constants.sql

-- R-03 FORA_BBOX: records outside Rio de Janeiro metropolitan bounding box (WGS84)
-- Bbox: lat -23.1 to -22.7, lon -43.8 to -43.1
-- Expected: 0 (filtered at ingestion pipeline)
SELECT
    'R-03 FORA_BBOX' AS rule,
    COUNT(*) AS count,
    '~46123 expected (spec 005; bbox residue vs ingestion)' AS expected
FROM gps.bus_tracking
WHERE latitude  NOT BETWEEN -23.1 AND -22.7
   OR longitude NOT BETWEEN -43.8 AND -43.1;
