WITH changes AS (
  SELECT
    'production_orders_cdc' AS source,
    load_date,
    upper(operation) AS operation
  FROM __BRONZE_DATABASE__.v_production_orders_cdc
  UNION ALL
  SELECT
    'dealer_sales' AS source,
    load_date,
    upper(operation) AS operation
  FROM __BRONZE_DATABASE__.v_dealer_sales
)
SELECT
  source,
  load_date,
  SUM(CASE WHEN operation IN ('INSERT', 'I') THEN 1 ELSE 0 END) AS I,
  SUM(CASE WHEN operation IN ('UPDATE', 'U') THEN 1 ELSE 0 END) AS U,
  SUM(CASE WHEN operation IN ('DELETE', 'D') THEN 1 ELSE 0 END) AS D,
  COUNT(*) AS total_rows
FROM changes
GROUP BY source, load_date
ORDER BY load_date, source;
