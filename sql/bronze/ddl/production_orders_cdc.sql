CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.production_orders_cdc_base (
  production_order_id string,
  vin string,
  plant_code string,
  planned_start string,
  planned_completion string,
  actual_start string,
  actual_completion string,
  status string,
  units_produced string,
  standard_hours string,
  actual_hours string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=production_orders_cdc/schema=base/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=production_orders_cdc/schema=base/load_date=${load_date}/'
);

CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.production_orders_cdc_delta (
  batch_id string,
  change_timestamp string,
  operation string,
  production_order_id string,
  vin string,
  plant_code string,
  completion_date string,
  units_produced string,
  actual_hours string,
  rework_hours string,
  defect_count string,
  primary_defect_code string,
  first_pass_flag string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=production_orders_cdc/schema=delta/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=production_orders_cdc/schema=delta/load_date=${load_date}/'
);
