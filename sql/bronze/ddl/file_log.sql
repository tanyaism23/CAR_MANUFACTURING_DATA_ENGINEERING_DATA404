CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.file_log (
  source_file string,
  source string,
  schema_variant string,
  load_date string,
  run_id string,
  status string,
  reason string,
  record_count bigint,
  checked_at string
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/audit/file_log/';
