CREATE OR REPLACE VIEW v_sales_detail AS
SELECT f.series_id, f.day, c.date, c.month, c.weekday, c.event_flag, s.store_id, s.state_id,
       p.item_id,p.dept_id,p.cat_id,f.units,f.price_cents,f.revenue_cents
FROM fact_sales f JOIN dim_calendar c USING(day) JOIN dim_series x USING(series_id)
JOIN dim_product p USING(item_id) JOIN dim_store s USING(store_id);

CREATE OR REPLACE VIEW v_monthly_sales AS
SELECT month,store_id,state_id,dept_id,cat_id,
       SUM(units) AS units, SUM(revenue_cents)/100.0 AS revenue
FROM v_sales_detail GROUP BY 1,2,3,4,5;

CREATE OR REPLACE VIEW v_product_sales AS
SELECT series_id,item_id,store_id,state_id,dept_id,cat_id,
       SUM(units) AS units,SUM(revenue_cents)/100.0 AS revenue,
       SUM(CASE WHEN day>1941-28 THEN units ELSE 0 END) AS trailing_28_units,
       SUM(CASE WHEN day>1941-365 THEN revenue_cents ELSE 0 END)/100.0 AS trailing_year_revenue
FROM v_sales_detail GROUP BY 1,2,3,4,5,6;

CREATE OR REPLACE VIEW v_forecast_daily AS
SELECT c.date::text AS date,c.day,s.store_id,s.state_id,p.dept_id,p.cat_id,f.phase,
       SUM(actual_units) AS actual_units,SUM(model_units) AS model_units,
       SUM(baseline_units) AS baseline_units,SUM(planned_units) AS planned_units,
       SUM(ABS(model_units-actual_units)) AS model_abs_error,
       SUM(ABS(baseline_units-actual_units)) AS baseline_abs_error,
       SUM(POWER(model_units-actual_units,2)) AS model_squared_error,
       SUM(POWER(baseline_units-actual_units,2)) AS baseline_squared_error,
       COUNT(actual_units) AS observed_rows
FROM fact_forecast f JOIN dim_calendar c USING(day) JOIN dim_series x USING(series_id)
JOIN dim_product p USING(item_id) JOIN dim_store s USING(store_id)
GROUP BY 1,2,3,4,5,6,7;

CREATE OR REPLACE VIEW v_inventory_plan AS
SELECT i.series_id,p.item_id,s.store_id,s.state_id,p.dept_id,p.cat_id,
       i.lead_days,i.assumed_on_hand,i.safety_stock,i.lead_demand,i.reorder_point,i.recommended_order,i.at_risk
FROM fact_inventory i JOIN dim_series x USING(series_id)
JOIN dim_product p USING(item_id) JOIN dim_store s USING(store_id);

