SELECT v.model_name AS model, l.plant_name AS plant, CAST(p.completion_date AS VARCHAR) AS completed,
 p.units_produced AS units, p.actual_hours AS work_hours, p.cycle_hours,
 CASE WHEN p.first_pass_flag IS NOT NULL THEN 100 ELSE 0 END AS coverage,
 100*p.first_pass_flag AS first_pass, 100*p.defect_count AS defects, p.rework_hours,
 CASE WHEN COALESCE(s.balance,0)=0 THEN DATEDIFF(day,p.completion_date,DATE '{asof}') END AS aging
FROM gold.fact_production p
JOIN gold.dim_vehicle v ON v.vehicle_key=p.vehicle_key
JOIN gold.dim_plant l ON l.plant_key=p.plant_key
LEFT JOIN (SELECT vin,SUM(units_sold) AS balance FROM gold.fact_sales WHERE invoice_date<=DATE '{asof}' GROUP BY vin) s
 ON s.vin=p.vin
WHERE p.completion_date<=DATE '{asof}'
