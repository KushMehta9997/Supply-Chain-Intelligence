"""Direct 28-day feature design: demand-derived features use lags >= 28."""
from pathlib import Path
import pandas as pd
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
CAT=["item_id","dept_id","cat_id","store_id","state_id"]
FEATURES=CAT+["day","weekday_num","month_num","event_flag","snap","lag28","lag35","lag42","lag49","lag56","mean28","mean56","std28","price_lag28"]

def make_features():
    hist=pd.read_csv(DATA/"fact_sales.csv",dtype={"series_id":"int32","day":"int32","units":"float32","price_cents":"float32"})
    dim=pd.read_csv(DATA/"series.csv")
    cal=pd.read_csv(DATA/"calendar_clean.csv")
    future=pd.MultiIndex.from_product([dim.series_id,range(1942,1970)],names=["series_id","day"]).to_frame(index=False)
    f=pd.concat([hist,future],ignore_index=True).sort_values(["series_id","day"]).reset_index(drop=True)
    f=f.merge(dim,on="series_id",validate="many_to_one").merge(cal,on="day",validate="many_to_one")
    f["weekday_num"]=pd.to_datetime(f.date).dt.dayofweek
    f["month_num"]=pd.to_datetime(f.date).dt.month
    f["snap"]=np.select([f.state_id.eq("CA"),f.state_id.eq("TX"),f.state_id.eq("WI")],[f.snap_CA,f.snap_TX,f.snap_WI],default=0).astype("int8")
    g=f.groupby("series_id",sort=False).units
    for lag in (28,35,42,49,56):
        f[f"lag{lag}"]=g.shift(lag).astype("float32")
    lagged=f.groupby("series_id",sort=False).units.shift(28)
    l=lagged.groupby(f.series_id,sort=False)
    for window in (28,56):
        f[f"mean{window}"]=l.transform(lambda s:s.rolling(window,min_periods=1).mean()).astype("float32")
    f["std28"]=l.transform(lambda s:s.rolling(28,min_periods=2).std()).astype("float32")
    f["price_lag28"]=f.groupby("series_id",sort=False).price_cents.shift(28)
    f["baseline"]=f[["lag28","lag35","lag42","lag49"]].mean(axis=1)
    for col in CAT: f[col]=f[col].astype("category")
    return f

