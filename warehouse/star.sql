-- dim_date
SELECT date_key,full_date,day,month,quarter,year,week FROM src_calendar WHERE NOT is_deleted
UNION ALL SELECT 0,NULL,NULL,NULL,NULL,NULL,NULL
-- dim_vehicle
SELECT sha2(v.vin,256) AS vehicle_key,v.vin,v.model_code,coalesce(m.model_name,'UNKNOWN') AS model_name,
       v.variant,v.engine_type,v.fuel_type,v.model_year
FROM src_vehicle v LEFT JOIN src_model m ON v.model_code=m.model_code AND NOT m.is_deleted
WHERE NOT v.is_deleted
UNION ALL SELECT '0','UNKNOWN','UNKNOWN','UNKNOWN',NULL,NULL,NULL,NULL
-- dim_plant
SELECT sha2(plant_code,256) AS plant_key,plant_code,plant_name,city,state,country,daily_capacity
FROM src_plant WHERE NOT is_deleted
UNION ALL SELECT '0','UNKNOWN','UNKNOWN',NULL,NULL,NULL,NULL
-- dim_dealer
SELECT sha2(dealer_code,256) AS dealer_key,dealer_code,dealer_name,region,city,state
FROM src_dealer WHERE NOT is_deleted
UNION ALL SELECT '0','UNKNOWN','UNKNOWN','UNKNOWN',NULL,NULL
-- dim_defect
SELECT sha2(primary_defect_code,256) AS defect_key, primary_defect_code AS defect_code,
       primary_defect_code AS defect_category, CAST(NULL AS STRING) AS severity,
       CAST(NULL AS STRING) AS defect_description
FROM src_production WHERE primary_defect_code NOT IN ('NONE','UNKNOWN')
GROUP BY primary_defect_code
UNION ALL SELECT '0','UNKNOWN','UNKNOWN',NULL,NULL
UNION ALL SELECT sha2('NONE',256),'NONE','No Defect',NULL,'No Defect'
-- fact_production
SELECT p.production_order_id,p.vin,coalesce(v.vehicle_key,'0') AS vehicle_key,
       coalesce(l.plant_key,'0') AS plant_key,coalesce(a.date_key,0) AS start_date_key,
       coalesce(b.date_key,0) AS completion_date_key,coalesce(d.defect_key,'0') AS defect_key,
       p.units_produced,p.actual_hours,p.standard_hours,p.rework_hours,p.defect_count,p.first_pass_flag,
       p.actual_start,p.actual_completion,p.completion_date,
       CAST((unix_timestamp(p.actual_completion)-unix_timestamp(p.actual_start))/3600.0 AS DECIMAL(18,2)) AS cycle_hours,
       p.batch_id,p.source_file,p.change_timestamp,p.event_id
FROM src_production p
LEFT JOIN dim_vehicle v ON p.vin=v.vin
LEFT JOIN dim_plant l ON p.plant_code=l.plant_code
LEFT JOIN dim_defect d ON p.primary_defect_code=d.defect_code
LEFT JOIN dim_date a ON CAST(p.actual_start AS DATE)=a.full_date
LEFT JOIN dim_date b ON p.completion_date=b.full_date
WHERE NOT p.is_deleted AND p.status='COMPLETED'
-- fact_sales
SELECT s.invoice_id,s.invoice_line_no,s.vin,coalesce(v.vehicle_key,'0') AS vehicle_key,
       coalesce(d.dealer_key,'0') AS dealer_key,coalesce(i.date_key,0) AS invoice_date_key,s.invoice_date,
       s.units_sold,s.gross_amount,s.discount_amount,s.net_sales_amount,s.currency,
       CASE WHEN s.units_sold<0 THEN 'RETURN' WHEN s.operation='UPDATE' THEN 'CORRECTED' ELSE 'POSTED' END AS sale_status,
       s.batch_id,s.source_file,s.change_timestamp,s.event_id
FROM src_sales s
LEFT JOIN dim_vehicle v ON s.vin=v.vin
LEFT JOIN dim_dealer d ON s.dealer_code=d.dealer_code
LEFT JOIN dim_date i ON s.invoice_date=i.full_date
WHERE NOT s.is_deleted
