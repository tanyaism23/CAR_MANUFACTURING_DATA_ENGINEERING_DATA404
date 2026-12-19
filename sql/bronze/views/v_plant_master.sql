CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_plant_master AS
WITH source_rows AS (
  SELECT
    plant_code,
    plant_name,
    city,
    state,
    country,
    daily_capacity_units,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.plant_master
)
SELECT
  r.plant_code,
  r.plant_name,
  r.city,
  r.state,
  r.country,
  r.daily_capacity_units,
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
