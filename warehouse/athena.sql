WITH ranked_sales AS (
  SELECT vin,invoice_date,units_sold,
    SUM(units_sold) OVER (PARTITION BY vin) AS balance,
    ROW_NUMBER() OVER (PARTITION BY vin ORDER BY invoice_date DESC,change_timestamp DESC,invoice_id DESC,invoice_line_no DESC) AS rn
  FROM fact_sales WHERE invoice_date<=CAST('{asof}' AS DATE)
), sold AS (
  SELECT vin,invoice_date FROM ranked_sales WHERE rn=1 AND balance>0 AND units_sold>0
), completed AS (
  SELECT p.*,ROW_NUMBER() OVER (PARTITION BY vin ORDER BY completion_date DESC,production_order_id DESC) AS rn
  FROM fact_production p WHERE completion_date<=CAST('{asof}' AS DATE)
), timeline AS (
  SELECT AVG(CASE WHEN s.invoice_date>=p.completion_date THEN date_diff('day',p.completion_date,s.invoice_date) END) AS lead_days,
         AVG(CASE WHEN s.vin IS NULL THEN date_diff('day',p.completion_date,CAST('{asof}' AS DATE)) END) AS aging_proxy_days,
         SUM(CASE WHEN s.vin IS NULL THEN 1 ELSE 0 END) AS unsold_proxy
  FROM completed p LEFT JOIN sold s ON p.vin=s.vin WHERE p.rn=1
), factory AS (
  SELECT SUM(units_produced) AS volume,
         CAST(SUM(actual_hours) AS DOUBLE)/NULLIF(SUM(units_produced),0) AS manufacturing_hours,
         AVG(cycle_hours) AS cycle_hours,COUNT(cycle_hours) AS timed_orders,
         COUNT(first_pass_flag) AS inspected,
         100e0*COUNT(first_pass_flag)/NULLIF(COUNT(*),0) AS coverage_pct,
         100e0*SUM(first_pass_flag)/NULLIF(COUNT(first_pass_flag),0) AS inspected_fpy_pct,
         100e0*SUM(defect_count)/NULLIF(SUM(CASE WHEN defect_count IS NOT NULL THEN units_produced END),0) AS inspected_defects_per_100,
         CAST(SUM(rework_hours) AS DOUBLE)/NULLIF(SUM(CASE WHEN rework_hours IS NOT NULL THEN units_produced END),0) AS inspected_rework_hours
  FROM completed WHERE units_produced>0
), sales AS (
  SELECT currency,SUM(units_sold) AS units_sold,SUM(gross_amount) AS gross,SUM(discount_amount) AS discount,
         SUM(net_sales_amount) AS revenue,
         SUM(CASE WHEN units_sold>0 THEN net_sales_amount END)/NULLIF(SUM(CASE WHEN units_sold>0 THEN units_sold END),0) AS asp,
         100e0*SUM(discount_amount)/NULLIF(SUM(gross_amount),0) AS discount_pct
  FROM fact_sales WHERE invoice_date<=CAST('{asof}' AS DATE) GROUP BY currency
)
SELECT * FROM factory CROSS JOIN timeline LEFT JOIN sales ON 1=1
