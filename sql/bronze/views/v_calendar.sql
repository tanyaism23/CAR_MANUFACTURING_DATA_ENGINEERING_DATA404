CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_calendar AS
WITH source_rows AS (
  SELECT
    date_key,
    full_date,
    day,
    month,
    quarter,
    year,
    week,
    day_name,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.calendar
)
SELECT
  r.date_key,
  r.full_date,
  r.day,
  r.month,
  r.quarter,
  r.year,
  r.week,
  r.day_name,
  r.source_file,
  r.load_date
FROM source_rows r
WHERE EXISTS (
  SELECT 1 FROM __BRONZE_DATABASE__.file_log f
  WHERE f.source_file = r.source_file AND f.status = 'PASSED'
)
AND NOT EXISTS (
  SELECT 1 FROM __BRONZE_DATABASE__.file_log f
  WHERE f.source_file = r.source_file AND f.status = 'FAILED'
);
