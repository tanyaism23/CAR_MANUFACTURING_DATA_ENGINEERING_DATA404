CREATE OR REPLACE VIEW __BRONZE_DATABASE__.v_dealer_master AS
WITH source_rows AS (
  SELECT
    dealer_code,
    dealer_name,
    region,
    city,
    state,
    "$path" AS source_file,
    load_date
  FROM __BRONZE_DATABASE__.dealer_master
)
SELECT
  r.dealer_code,
  r.dealer_name,
  r.region,
  r.city,
  r.state,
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
