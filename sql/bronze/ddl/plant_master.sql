CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.plant_master (
  plant_code string,
  plant_name string,
  city string,
  state string,
  country string,
  daily_capacity_units string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=plant_master/schema=default/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=plant_master/schema=default/load_date=${load_date}/'
);
