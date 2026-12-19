CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.dealer_sales_base (
  invoice_id string,
  invoice_line_no string,
  vin string,
  dealer_code string,
  invoice_date string,
  quantity string,
  gross_sales_amount string,
  discount_amount string,
  net_sales_amount string,
  currency string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=dealer_sales/schema=base/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=dealer_sales/schema=base/load_date=${load_date}/'
);

CREATE EXTERNAL TABLE IF NOT EXISTS __BRONZE_DATABASE__.dealer_sales_delta (
  batch_id string,
  change_timestamp string,
  operation string,
  invoice_id string,
  invoice_line_no string,
  vin string,
  dealer_code string,
  invoice_date string,
  units_sold string,
  gross_amount string,
  discount_amount string,
  net_sales_amount string,
  currency string
)
PARTITIONED BY (load_date string)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"', 'escapeChar' = '\\')
STORED AS TEXTFILE
LOCATION 's3://__BRONZE_BUCKET__/bronze/source=dealer_sales/schema=delta/'
TBLPROPERTIES (
  'skip.header.line.count' = '1',
  'projection.enabled' = 'true',
  'projection.load_date.type' = 'date',
  'projection.load_date.format' = 'yyyy-MM-dd',
  'projection.load_date.range' = '2020-01-01,NOW',
  'projection.load_date.interval' = '1',
  'projection.load_date.interval.unit' = 'DAYS',
  'storage.location.template' = 's3://__BRONZE_BUCKET__/bronze/source=dealer_sales/schema=delta/load_date=${load_date}/'
);
