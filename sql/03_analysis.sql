-- 1. Overall warehouse totals
SELECT COUNT(*) AS sku_store_days, SUM(units) AS units, SUM(revenue_cents)/100.0 AS revenue FROM fact_sales;

-- 2. Monthly revenue trend and month-over-month growth (partial last month stays labeled)
WITH m AS (SELECT month,SUM(revenue) revenue FROM v_monthly_sales GROUP BY month)
SELECT month,revenue, ROUND((revenue-LAG(revenue) OVER(ORDER BY month))/NULLIF(LAG(revenue) OVER(ORDER BY month),0)*100,2) AS mom_pct FROM m ORDER BY month;

-- 3. Top product within each department by annual revenue
WITH p AS (SELECT dept_id,item_id,SUM(trailing_year_revenue) revenue FROM v_product_sales GROUP BY 1,2),
r AS (SELECT *,DENSE_RANK() OVER(PARTITION BY dept_id ORDER BY revenue DESC) AS rank FROM p)
SELECT * FROM r WHERE rank<=5 ORDER BY dept_id,rank;

-- 4. Holdout forecast comparison (SKU-store-day grain)
SELECT dept_id, SUM(actual_units) AS actual, SUM(model_abs_error)/NULLIF(SUM(actual_units),0) AS model_wape,
SUM(baseline_abs_error)/NULLIF(SUM(actual_units),0) AS baseline_wape,
SQRT(SUM(model_squared_error)/NULLIF(SUM(observed_rows),0)) AS model_rmse
FROM v_forecast_daily WHERE phase='Holdout' GROUP BY dept_id ORDER BY model_wape DESC;

-- 5. Forecast next 28 days by store and department
SELECT store_id,dept_id,ROUND(SUM(planned_units),2) AS planned_units
FROM v_forecast_daily WHERE phase='Forecast' GROUP BY 1,2 ORDER BY 3 DESC;

-- 6. Simulated stock risk by lead-time scenario
SELECT lead_days,COUNT(*) AS series,SUM(at_risk) AS at_risk,
SUM(recommended_order) AS order_units,SUM(safety_stock) AS safety_units
FROM v_inventory_plan GROUP BY 1 ORDER BY 1;

-- 7. High simulated order requirement within each scenario
WITH r AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY lead_days ORDER BY recommended_order DESC,series_id) AS rank
FROM v_inventory_plan)
SELECT lead_days,item_id,store_id,recommended_order,at_risk FROM r WHERE rank<=10 ORDER BY lead_days,rank;

-- 8. Weekday sales pattern with per-day denominator
SELECT weekday,COUNT(DISTINCT day) AS days,SUM(units) AS total_units,
ROUND(SUM(units)::numeric/COUNT(DISTINCT day),2) AS avg_daily_units
FROM v_sales_detail GROUP BY weekday ORDER BY avg_daily_units DESC;

