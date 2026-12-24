"""Create the dedicated warehouse, reconcile totals, and export Power BI snapshots."""
from pathlib import Path
import os,getpass,json
import psycopg2
from psycopg2 import sql

ROOT=Path(__file__).resolve().parents[1]
DATA,OUT=ROOT/"data",ROOT/"outputs"
DB="supply_chain_intelligence"

def connect(database,password):
    return psycopg2.connect(host=os.getenv("PGHOST","127.0.0.1"),port=int(os.getenv("PGPORT","5432")),
                            user=os.getenv("PGUSER","postgres"),password=password,dbname=database)

def copy(c,table,file,columns=None):
    cols=sql.SQL("") if columns is None else sql.SQL(" ({})").format(sql.SQL(",").join(map(sql.Identifier,columns)))
    statement=sql.SQL("COPY {}{} FROM STDIN WITH CSV HEADER").format(sql.Identifier(table),cols)
    with file.open(encoding="utf-8-sig") as f: c.copy_expert(statement.as_string(c),f)

def export(c,query,file):
    with file.open("w",encoding="utf-8",newline="") as f: c.copy_expert(f"COPY ({query}) TO STDOUT WITH CSV HEADER",f)

def main():
    pw=os.getenv("PGPASSWORD") or getpass.getpass("PostgreSQL password: ")
    admin=connect("postgres",pw)
    admin.autocommit=True
    try:
        with admin.cursor() as c:
            c.execute("SELECT 1 FROM pg_database WHERE datname=%s",(DB,))
            if not c.fetchone(): c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB)))
    finally: admin.close()
    qc=json.loads((OUT/"data_quality.json").read_text(encoding="utf-8-sig"))
    model=json.loads((OUT/"model_metrics.json").read_text(encoding="utf-8-sig"))
    with connect(DB,pw) as conn,conn.cursor() as c:
        c.execute((ROOT/"sql/01_schema.sql").read_text(encoding="utf-8-sig"))
        c.execute("CREATE TEMP TABLE stage_series(series_id integer,item_id text,dept_id text,cat_id text,store_id text,state_id text)")
        copy(c,"stage_series",DATA/"series.csv")
        c.execute("INSERT INTO dim_product SELECT DISTINCT item_id,dept_id,cat_id FROM stage_series ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO dim_store SELECT DISTINCT store_id,state_id FROM stage_series ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO dim_series SELECT series_id,item_id,store_id FROM stage_series ON CONFLICT DO NOTHING")
        c.execute("CREATE TEMP TABLE stage_calendar (LIKE dim_calendar INCLUDING DEFAULTS)")
        copy(c,"stage_calendar",DATA/"calendar_clean.csv")
        c.execute("INSERT INTO dim_calendar SELECT * FROM stage_calendar ON CONFLICT DO NOTHING")
        c.execute("SELECT COUNT(*) FROM fact_weekly_price")
        if c.fetchone()[0]==0: copy(c,"fact_weekly_price",DATA/"prices_clean.csv",["store_id","item_id","wm_yr_wk","price_cents"])
        c.execute("SELECT COUNT(*) FROM fact_sales")
        if c.fetchone()[0]==0:
            copy(c,"fact_sales",DATA/"fact_sales.csv")
        c.execute("SELECT COUNT(*),SUM(units),SUM(revenue_cents) FROM fact_sales")
        total=c.fetchone()
        assert total==(qc["daily_fact_rows"],qc["total_units"],qc["revenue_cents"]),f"Warehouse mismatch: {total}"
        print("Warehouse totals match source validation:",total,flush=True)
        c.execute("CREATE TEMP TABLE stage_forecast(series_id integer,day integer,date text,store_id text,state_id text,dept_id text,cat_id text,item_id text,phase text,units numeric,lightgbm numeric,baseline numeric,planned numeric,abs_error_model numeric,abs_error_baseline numeric,squared_error_model numeric,squared_error_baseline numeric)")
        copy(c,"stage_forecast",DATA/"forecast_detail.csv")
        c.execute("""INSERT INTO fact_forecast SELECT series_id,day,phase,units,lightgbm,baseline,planned FROM stage_forecast
                     ON CONFLICT(series_id,day) DO UPDATE SET phase=excluded.phase,actual_units=excluded.actual_units,
                     model_units=excluded.model_units,baseline_units=excluded.baseline_units,planned_units=excluded.planned_units""")
        c.execute("CREATE TEMP TABLE stage_inventory(series_id integer,lead_days integer,assumed_on_hand numeric,safety_stock numeric,lead_demand numeric,reorder_point numeric,recommended_order numeric,at_risk smallint,item_id text,dept_id text,cat_id text,store_id text,state_id text)")
        copy(c,"stage_inventory",DATA/"inventory_scenarios.csv")
        c.execute("""INSERT INTO fact_inventory SELECT series_id,lead_days,assumed_on_hand,safety_stock,lead_demand,reorder_point,recommended_order,at_risk FROM stage_inventory
                     ON CONFLICT(series_id,lead_days) DO UPDATE SET assumed_on_hand=excluded.assumed_on_hand,safety_stock=excluded.safety_stock,
                     lead_demand=excluded.lead_demand,reorder_point=excluded.reorder_point,recommended_order=excluded.recommended_order,at_risk=excluded.at_risk""")
        c.execute((ROOT/"sql/02_views.sql").read_text(encoding="utf-8-sig"))
        c.execute("SELECT COUNT(*),COUNT(actual_units) FROM fact_forecast")
        assert c.fetchone()==(qc["selected_series"]*56,qc["selected_series"]*28)
        c.execute("SELECT COUNT(*) FROM fact_inventory")
        assert c.fetchone()[0]==qc["selected_series"]*3
        c.execute("SELECT SUM(model_abs_error)/SUM(actual_units),SUM(baseline_abs_error)/SUM(actual_units) FROM v_forecast_daily WHERE phase='Holdout'")
        a,b=c.fetchone()
        assert abs(float(a)-model["lightgbm"]["WAPE"])<1e-6
        assert abs(float(b)-model["seasonal_baseline"]["WAPE"])<1e-6
        print("Forecast errors reconciled with SQL.",flush=True)
        for view,name,order in [("v_monthly_sales","monthly_sales","month,store_id,dept_id"),
             ("v_product_sales","product_sales","store_id,item_id"),("v_forecast_daily","forecast_daily","day,store_id,dept_id"),
             ("v_inventory_plan","inventory_plan","lead_days,series_id")]:
            export(c,f"SELECT * FROM {view} ORDER BY {order}",OUT/f"{name}.csv")
        raw=(ROOT/"sql/03_analysis.sql").read_text(encoding="utf-8-sig")
        clean="\n".join(line for line in raw.splitlines() if not line.strip().startswith("--"))
        for i,q in enumerate(filter(str.strip,clean.split(";")),1): export(c,q.strip(),OUT/f"analysis_{i:02d}.csv")
    print("Database and 12 report exports completed.",flush=True)

if __name__=="__main__": main()

