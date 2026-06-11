\i sql/verify/00_constants.sql

-- R-02 LAT_ZERO: records with latitude = 0 or longitude = 0 (GPS sentinel value)
-- Expected: 0 (filtered at ingestion pipeline)
SELECT
    'R-02 LAT_ZERO' AS rule,
    COUNT(*) AS count,
    '0 — filtered at ingestion' AS expected
FROM gps.bus_tracking
WHERE latitude = 0 OR longitude = 0;
