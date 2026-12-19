CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.dim_date (
    "date_key" int NOT NULL,
    "full_date" date,
    "day" int,
    "month" int,
    "quarter" int,
    "year" int,
    "week" int
);

CREATE TABLE IF NOT EXISTS gold.dim_vehicle (
    "vehicle_key" varchar(256) NOT NULL,
    "vin" varchar(256),
    "model_code" varchar(256),
    "model_name" varchar(256),
    "variant" varchar(256),
    "engine_type" varchar(256),
    "fuel_type" varchar(256),
    "model_year" int
);

CREATE TABLE IF NOT EXISTS gold.dim_plant (
    "plant_key" varchar(256) NOT NULL,
    "plant_code" varchar(256),
    "plant_name" varchar(256),
    "city" varchar(256),
    "state" varchar(256),
    "country" varchar(256),
    "daily_capacity" int
);

CREATE TABLE IF NOT EXISTS gold.dim_dealer (
    "dealer_key" varchar(256) NOT NULL,
    "dealer_code" varchar(256),
    "dealer_name" varchar(256),
    "region" varchar(256),
    "city" varchar(256),
    "state" varchar(256)
);

CREATE TABLE IF NOT EXISTS gold.dim_defect (
    "defect_key" varchar(256) NOT NULL,
    "defect_code" varchar(256),
    "defect_category" varchar(256),
    "severity" varchar(256),
    "defect_description" varchar(256)
);

CREATE TABLE IF NOT EXISTS gold.fact_production (
    "production_order_id" varchar(256) NOT NULL,
    "vin" varchar(256) NOT NULL,
    "vehicle_key" varchar(256) NOT NULL,
    "plant_key" varchar(256) NOT NULL,
    "start_date_key" int NOT NULL,
    "completion_date_key" int NOT NULL,
    "defect_key" varchar(256) NOT NULL,
    "units_produced" int,
    "actual_hours" decimal(18,2),
    "standard_hours" decimal(18,2),
    "rework_hours" decimal(18,2),
    "defect_count" int,
    "first_pass_flag" int,
    "actual_start" timestamp,
    "actual_completion" timestamp,
    "completion_date" date,
    "cycle_hours" decimal(18,2),
    "batch_id" varchar(256),
    "source_file" varchar(256),
    "change_timestamp" timestamp,
    "event_id" varchar(256)
);

CREATE TABLE IF NOT EXISTS gold.fact_sales (
    "invoice_id" varchar(256) NOT NULL,
    "invoice_line_no" int NOT NULL,
    "vin" varchar(256),
    "vehicle_key" varchar(256) NOT NULL,
    "dealer_key" varchar(256) NOT NULL,
    "invoice_date_key" int NOT NULL,
    "invoice_date" date,
    "units_sold" int,
    "gross_amount" decimal(18,2),
    "discount_amount" decimal(18,2),
    "net_sales_amount" decimal(18,2),
    "currency" varchar(256),
    "sale_status" varchar(256),
    "batch_id" varchar(256),
    "source_file" varchar(256),
    "change_timestamp" timestamp,
    "event_id" varchar(256)
);

CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.batch_audit (
    batch_id varchar(16), source_name varchar(32), inserted int, updated int, deleted int,
    quarantined int, reconciliation varchar(12), production int, sales int, revenue decimal(18,2),
    approved_at timestamp
);
