WITH vin_rows AS (
  SELECT 'vehicle_master' AS source, load_date, vin
  FROM __BRONZE_DATABASE__.v_vehicle_master
  UNION ALL
  SELECT 'production_orders_cdc', load_date, vin
  FROM __BRONZE_DATABASE__.v_production_orders_cdc
  UNION ALL
  SELECT 'quality_inspections', load_date, vin
  FROM __BRONZE_DATABASE__.v_quality_inspections
  UNION ALL
  SELECT 'dealer_sales', load_date, vin
  FROM __BRONZE_DATABASE__.v_dealer_sales
),
vin_profile AS (
  SELECT
    source,
    load_date,
    COUNT_IF(vin IS NULL OR trim(vin) = '') AS blank_vins,
    COUNT_IF(
      vin IS NOT NULL
      AND trim(vin) <> ''
      AND NOT regexp_like(upper(trim(vin)), '^[A-HJ-NPR-Z0-9]{17}$')
    ) AS invalid_vins
  FROM vin_rows
  GROUP BY source, load_date
),
duplicate_profile AS (
  SELECT
    'vehicle_master' AS source,
    load_date,
    COUNT(*) - COUNT(DISTINCT vin) AS duplicate_key_rows
  FROM __BRONZE_DATABASE__.v_vehicle_master
  GROUP BY load_date
  UNION ALL
  SELECT
    'production_orders_cdc',
    load_date,
    COUNT(*) - COUNT(DISTINCT concat(
      source_file, '|', coalesce(change_timestamp, ''), '|',
      operation, '|', production_order_id
    ))
  FROM __BRONZE_DATABASE__.v_production_orders_cdc
  GROUP BY load_date
  UNION ALL
  SELECT
    'quality_inspections',
    load_date,
    COUNT(*) - COUNT(DISTINCT inspection_id)
  FROM __BRONZE_DATABASE__.v_quality_inspections
  GROUP BY load_date
  UNION ALL
  SELECT
    'dealer_sales',
    load_date,
    COUNT(*) - COUNT(DISTINCT concat(
      source_file, '|', coalesce(change_timestamp, ''), '|',
      operation, '|', invoice_id, '|', invoice_line_no
    ))
  FROM __BRONZE_DATABASE__.v_dealer_sales
  GROUP BY load_date
  UNION ALL
  SELECT 'model_catalog', load_date, COUNT(*) - COUNT(DISTINCT model_code)
  FROM __BRONZE_DATABASE__.v_model_catalog
  GROUP BY load_date
  UNION ALL
  SELECT 'plant_master', load_date, COUNT(*) - COUNT(DISTINCT plant_code)
  FROM __BRONZE_DATABASE__.v_plant_master
  GROUP BY load_date
  UNION ALL
  SELECT 'dealer_master', load_date, COUNT(*) - COUNT(DISTINCT dealer_code)
  FROM __BRONZE_DATABASE__.v_dealer_master
  GROUP BY load_date
  UNION ALL
  SELECT 'calendar', load_date, COUNT(*) - COUNT(DISTINCT date_key)
  FROM __BRONZE_DATABASE__.v_calendar
  GROUP BY load_date
),
orphan_profile AS (
  SELECT 'vehicle_model' AS check_name, COUNT(*) AS orphan_rows
  FROM __BRONZE_DATABASE__.v_vehicle_master v
  WHERE NOT EXISTS (
    SELECT 1
    FROM __BRONZE_DATABASE__.v_model_catalog m
    WHERE m.model_code = v.model_code
  )
  UNION ALL
  SELECT 'production_vehicle', COUNT(*)
  FROM __BRONZE_DATABASE__.v_production_orders_cdc p
  WHERE NOT EXISTS (
    SELECT 1 FROM __BRONZE_DATABASE__.v_vehicle_master v
    WHERE v.vin = p.vin
  )
  UNION ALL
  SELECT 'production_plant', COUNT(*)
  FROM __BRONZE_DATABASE__.v_production_orders_cdc p
  WHERE NOT EXISTS (
    SELECT 1 FROM __BRONZE_DATABASE__.v_plant_master m
    WHERE m.plant_code = p.plant_code
  )
  UNION ALL
  SELECT 'inspection_production', COUNT(*)
  FROM __BRONZE_DATABASE__.v_quality_inspections q
  WHERE NOT EXISTS (
    SELECT 1 FROM __BRONZE_DATABASE__.v_production_orders_cdc p
    WHERE p.production_order_id = q.production_order_id
      AND p.vin = q.vin
  )
  UNION ALL
  SELECT 'sales_vehicle', COUNT(*)
  FROM __BRONZE_DATABASE__.v_dealer_sales s
  WHERE NOT EXISTS (
    SELECT 1 FROM __BRONZE_DATABASE__.v_vehicle_master v
    WHERE v.vin = s.vin
  )
  UNION ALL
  SELECT 'sales_dealer', COUNT(*)
  FROM __BRONZE_DATABASE__.v_dealer_sales s
  WHERE NOT EXISTS (
    SELECT 1 FROM __BRONZE_DATABASE__.v_dealer_master d
    WHERE d.dealer_code = s.dealer_code
  )
),
issue_rows AS (
  SELECT 'blank_vins' AS check_name, source, load_date, blank_vins AS issue_count
  FROM vin_profile
  UNION ALL
  SELECT 'invalid_vins', source, load_date, invalid_vins
  FROM vin_profile
  UNION ALL
  SELECT 'duplicate_key_rows', source, load_date, duplicate_key_rows
  FROM duplicate_profile
)
SELECT check_name, source, load_date, issue_count
FROM issue_rows
UNION ALL
SELECT check_name, 'all_sources', 'all_load_dates', orphan_rows
FROM orphan_profile
ORDER BY check_name, source, load_date;
