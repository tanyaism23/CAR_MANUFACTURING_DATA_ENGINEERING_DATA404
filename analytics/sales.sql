WITH invoices AS (
 SELECT s.*, SUM(units_sold) OVER (PARTITION BY vin) AS balance,
 ROW_NUMBER() OVER (PARTITION BY vin ORDER BY invoice_date DESC,change_timestamp DESC,invoice_id DESC,invoice_line_no DESC) AS rn
 FROM gold.fact_sales s WHERE invoice_date<=DATE '{asof}' AND currency='INR'
)
SELECT v.model_name AS model, d.region, d.dealer_name AS dealer, CAST(s.invoice_date AS VARCHAR) AS invoiced,
 s.units_sold AS units, s.gross_amount AS gross, s.discount_amount AS discount, s.net_sales_amount AS revenue,
 CASE WHEN s.units_sold>0 THEN s.net_sales_amount END AS positive_sale,
 CASE WHEN s.rn=1 AND s.balance>0 AND s.units_sold>0 AND p.completed<=s.invoice_date
      THEN DATEDIFF(day,p.completed,s.invoice_date) END AS lead_days
FROM invoices s JOIN gold.dim_vehicle v ON v.vehicle_key=s.vehicle_key
JOIN gold.dim_dealer d ON d.dealer_key=s.dealer_key
LEFT JOIN (SELECT vin,MAX(completion_date) AS completed FROM gold.fact_production GROUP BY vin) p ON s.vin=p.vin
