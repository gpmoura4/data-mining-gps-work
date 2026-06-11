\i sql/verify/00_constants.sql

-- R-01 COORD_NULA: records with NULL latitude or longitude
-- Expected: 0 (filtered at ingestion pipeline)
SELECT
    'R-01 COORD_NULA' AS rule,
    COUNT(*) AS count,
    '0 — filtered at ingestion' AS expected
FROM gps.bus_tracking
WHERE latitude IS NULL OR longitude IS NULL;
