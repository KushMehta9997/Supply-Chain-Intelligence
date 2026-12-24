CREATE TABLE IF NOT EXISTS dim_product (
 item_id text PRIMARY KEY, dept_id text NOT NULL, cat_id text NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_store (
 store_id text PRIMARY KEY, state_id text NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_series (
 series_id integer PRIMARY KEY, item_id text NOT NULL REFERENCES dim_product,
 store_id text NOT NULL REFERENCES dim_store, UNIQUE(item_id, store_id)
);
CREATE TABLE IF NOT EXISTS dim_calendar (
 day integer PRIMARY KEY, date date NOT NULL UNIQUE, wm_yr_wk integer NOT NULL,
 weekday text NOT NULL, month text NOT NULL, event_flag smallint CHECK(event_flag IN(0,1)),
 snap_ca smallint, snap_tx smallint, snap_wi smallint
);
CREATE TABLE IF NOT EXISTS fact_weekly_price (
 store_id text NOT NULL REFERENCES dim_store, item_id text NOT NULL REFERENCES dim_product,
 wm_yr_wk integer NOT NULL, price_cents integer NOT NULL CHECK(price_cents>0),
 PRIMARY KEY(store_id,item_id,wm_yr_wk)
);
CREATE TABLE IF NOT EXISTS fact_sales (
 series_id integer REFERENCES dim_series, day integer REFERENCES dim_calendar,
 units integer NOT NULL CHECK(units>=0), price_cents integer CHECK(price_cents>0),
 revenue_cents bigint NOT NULL CHECK(revenue_cents>=0),
 PRIMARY KEY(series_id,day),
 CHECK((units=0 AND revenue_cents=0) OR (price_cents IS NOT NULL AND revenue_cents=units::bigint*price_cents))
);
CREATE TABLE IF NOT EXISTS fact_forecast (
 series_id integer REFERENCES dim_series, day integer REFERENCES dim_calendar,
 phase text CHECK(phase IN('Holdout','Forecast')),
 actual_units numeric, model_units numeric NOT NULL CHECK(model_units>=0),
 baseline_units numeric NOT NULL CHECK(baseline_units>=0), planned_units numeric NOT NULL CHECK(planned_units>=0),
 PRIMARY KEY(series_id,day), CHECK((phase='Forecast' AND actual_units IS NULL) OR (phase='Holdout' AND actual_units IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS fact_inventory (
 series_id integer REFERENCES dim_series, lead_days integer CHECK(lead_days IN(7,14,21)),
 assumed_on_hand numeric NOT NULL, safety_stock numeric NOT NULL, lead_demand numeric NOT NULL,
 reorder_point numeric NOT NULL, recommended_order numeric NOT NULL, at_risk smallint CHECK(at_risk IN(0,1)),
 PRIMARY KEY(series_id,lead_days)
);
CREATE INDEX IF NOT EXISTS ix_fact_sales_day ON fact_sales(day);
CREATE INDEX IF NOT EXISTS ix_forecast_day ON fact_forecast(day);

