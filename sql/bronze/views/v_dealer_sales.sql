CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_dealer_sales AS
WITH source_rows AS (
  SELECT
    'DAY1' AS batch_id,
    CAST(NULL AS varchar) AS change_timestamp,
    'INSERT' AS operation,
    invoice_id,
    invoice_line_no,
    vin,
    dealer_code,
    invoice_date,
    quantity AS units_sold,
    gross_sales_amount AS gross_amount,
    discount_amount,
    net_sales_amount,
    currency,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.dealer_sales_base

  UNION ALL

  SELECT
    batch_id,
    change_timestamp,
    operation,
    invoice_id,
    invoice_line_no,
    vin,
    dealer_code,
    invoice_date,
    units_sold,
    gross_amount,
    discount_amount,
    net_sales_amount,
    currency,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.dealer_sales_delta
)
SELECT
  r.batch_id,
  r.change_timestamp,
  r.operation,
  r.invoice_id,
  r.invoice_line_no,
  r.vin,
  r.dealer_code,
  r.invoice_date,
  r.units_sold,
  r.gross_amount,
  r.discount_amount,
  r.net_sales_amount,
  r.currency,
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
