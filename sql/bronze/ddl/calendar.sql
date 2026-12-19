CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.calendar (
  date_key string,
  full_date string,
  day string,
  month string,
  quarter string,
  year string,
  week string,
  day_name string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=calendar/schema=default/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=calendar/schema=default/load_date=${load_date}/'
);
