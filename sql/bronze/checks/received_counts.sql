WITH latest_file_status AS (
  SELECT
    source_file,
    source,
    load_date,
    run_id,
    status,
    record_count,
    row_number() OVER (
      PARTITION BY source_file
      ORDER BY checked_at DESC, run_id DESC
    ) AS version_rank
  FROM __BRONZE_DATABASE__.file_log
),
file_counts AS (
  SELECT
    source,
    load_date,
    SUM(CASE WHEN status = 'PASSED' THEN record_count ELSE 0 END) AS passed_file_rows,
    SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) AS failed_files,
    COUNT(*) AS checked_files
  FROM latest_file_status
  WHERE version_rank = 1
  GROUP BY source, load_date
),
view_counts AS (
  SELECT 'vehicle_master' AS source, load_date, COUNT(*) AS visible_rows
  FROM __BRONZE_DATABASE__.v_vehicle_master
  GROUP BY load_date
  UNION ALL
  SELECT 'production_orders_cdc', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_production_orders_cdc
  GROUP BY load_date
  UNION ALL
  SELECT 'quality_inspections', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_quality_inspections
  GROUP BY load_date
  UNION ALL
  SELECT 'dealer_sales', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_dealer_sales
  GROUP BY load_date
  UNION ALL
  SELECT 'model_catalog', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_model_catalog
  GROUP BY load_date
  UNION ALL
  SELECT 'plant_master', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_plant_master
  GROUP BY load_date
  UNION ALL
  SELECT 'dealer_master', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_dealer_master
  GROUP BY load_date
  UNION ALL
  SELECT 'calendar', load_date, COUNT(*)
  FROM __BRONZE_DATABASE__.v_calendar
  GROUP BY load_date
)
SELECT
  f.source,
  f.load_date,
  f.checked_files,
  f.passed_file_rows,
  COALESCE(v.visible_rows, 0) AS visible_rows,
  f.failed_files,
  f.passed_file_rows = COALESCE(v.visible_rows, 0) AS file_count_matches_view
FROM file_counts f
LEFT JOIN view_counts v
  ON v.source = f.source AND v.load_date = f.load_date
ORDER BY f.load_date, f.source;
