CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_model_catalog AS
WITH source_rows AS (
  SELECT
    model_code,
    model_name,
    body_type,
    engine_type,
    fuel_type,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.model_catalog
)
SELECT
  r.model_code,
  r.model_name,
  r.body_type,
  r.engine_type,
  r.fuel_type,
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
