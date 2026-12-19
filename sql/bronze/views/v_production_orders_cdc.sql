CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_production_orders_cdc AS
WITH source_rows AS (
  SELECT
    'DAY1' AS batch_id,
    CAST(NULL AS varchar) AS change_timestamp,
    'INSERT' AS operation,
    production_order_id,
    vin,
    plant_code,
    planned_start,
    planned_completion,
    actual_start,
    actual_completion,
    status,
    units_produced,
    standard_hours,
    actual_hours,
    CAST(NULL AS varchar) AS completion_date,
    CAST(NULL AS varchar) AS rework_hours,
    CAST(NULL AS varchar) AS defect_count,
    CAST(NULL AS varchar) AS primary_defect_code,
    CAST(NULL AS varchar) AS first_pass_flag,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.production_orders_cdc_base

  UNION ALL

  SELECT
    batch_id,
    change_timestamp,
    operation,
    production_order_id,
    vin,
    plant_code,
    CAST(NULL AS varchar) AS planned_start,
    CAST(NULL AS varchar) AS planned_completion,
    CAST(NULL AS varchar) AS actual_start,
    CAST(NULL AS varchar) AS actual_completion,
    CAST(NULL AS varchar) AS status,
    units_produced,
    CAST(NULL AS varchar) AS standard_hours,
    actual_hours,
    completion_date,
    rework_hours,
    defect_count,
    primary_defect_code,
    first_pass_flag,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.production_orders_cdc_delta
)
SELECT
  r.batch_id,
  r.change_timestamp,
  r.operation,
  r.production_order_id,
  r.vin,
  r.plant_code,
  r.planned_start,
  r.planned_completion,
  r.actual_start,
  r.actual_completion,
  r.status,
  r.units_produced,
  r.standard_hours,
  r.actual_hours,
  r.completion_date,
  r.rework_hours,
  r.defect_count,
  r.primary_defect_code,
  r.first_pass_flag,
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
