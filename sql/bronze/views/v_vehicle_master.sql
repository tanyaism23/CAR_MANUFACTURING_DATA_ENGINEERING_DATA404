CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_vehicle_master AS
WITH source_rows AS (
  SELECT
    vin,
    model_code,
    variant,
    engine_type,
    fuel_type,
    model_year,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.vehicle_master
)
SELECT
  r.vin,
  r.model_code,
  r.variant,
  r.engine_type,
  r.fuel_type,
  r.model_year,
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
