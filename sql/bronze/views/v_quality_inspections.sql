CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_quality_inspections AS
WITH source_rows AS (
  SELECT
    inspection_id,
    production_order_id,
    vin,
    inspection_timestamp,
    defect_code,
    defect_count,
    first_pass_flag,
    rework_hours,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.quality_inspections
)
SELECT
  r.inspection_id,
  r.production_order_id,
  r.vin,
  r.inspection_timestamp,
  r.defect_code,
  r.defect_count,
  r.first_pass_flag,
  r.rework_hours,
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
