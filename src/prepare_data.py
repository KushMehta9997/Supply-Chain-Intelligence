"""Validate M5 inputs and build a reproducible, stratified SKU-store history."""
from pathlib import Path
import json, zipfile
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "data", ROOT / "outputs"
N_PER_DEPT = 10
RANK_END = 1885
RANK_START = RANK_END - 364
KEYS = ["item_id","dept_id","cat_id","store_id","state_id"]

def ensure_inputs():
    names = ["calendar.csv","sell_prices.csv","sales_train_evaluation.csv"]
    archive = DATA / "m5.zip"
    if archive.exists() and zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for name in names:
                paths = [n for n in z.namelist() if Path(n).name == name]
                if not paths:
                    raise ValueError(f"Missing {name} in M5 archive")
                if not (DATA/name).exists() or (DATA/name).stat().st_size != z.getinfo(paths[0]).file_size:
                    with z.open(paths[0]) as s, (DATA/name).open("wb") as d:
                        import shutil
                        shutil.copyfileobj(s,d)
    for name in names:
        if not (DATA/name).exists() or (DATA/name).stat().st_size < 1000:
            raise FileNotFoundError(f"Download {name} from the M5 source into data/")

def prepare():
    ensure_inputs()
    sales = DATA / "sales_train_evaluation.csv"
    header = pd.read_csv(sales, nrows=0).columns.tolist()
    days = [c for c in header if c.startswith("d_")]
    assert days == [f"d_{i}" for i in range(1,1942)]
    rankcols = [f"d_{i}" for i in range(RANK_START,RANK_END+1)]
    ranks = []
    total_source_series = 0
    for chunk in pd.read_csv(sales,usecols=KEYS+rankcols,chunksize=512,dtype={c:"int32" for c in rankcols}):
        total_source_series += len(chunk)
        ranks.append(chunk.assign(rank_units=chunk[rankcols].sum(axis=1))[["item_id","dept_id","rank_units"]])
    ranking = pd.concat(ranks).groupby(["dept_id","item_id"],as_index=False).rank_units.sum()
    ranking = ranking.sort_values(["dept_id","rank_units","item_id"],ascending=[True,False,True])
    selected = ranking.groupby("dept_id",sort=False).head(N_PER_DEPT)
    selected.to_csv(OUT/"selected_products.csv",index=False)
    items = set(selected.item_id)
    chunks=[]
    for chunk in pd.read_csv(sales,chunksize=256,dtype={c:"int32" for c in days}):
        match=chunk[chunk.item_id.isin(items)]
        if len(match): chunks.append(match)
    wide=pd.concat(chunks,ignore_index=True).sort_values(["store_id","item_id"]).reset_index(drop=True)
    assert not wide.duplicated(["store_id","item_id"]).any()
    assert (wide[days].to_numpy()>=0).all()
    assert len(wide)==len(items)*wide.store_id.nunique()
    dims=wide[KEYS].copy()
    dims.insert(0,"series_id",np.arange(1,len(dims)+1,dtype=np.int32))
    dims.to_csv(DATA/"series.csv",index=False)
    calendar=pd.read_csv(DATA/"calendar.csv")
    calendar=calendar.sort_values("date").reset_index(drop=True)
    assert pd.to_datetime(calendar.date).diff().dropna().eq(pd.Timedelta(days=1)).all()
    calendar["day"]=calendar.d.str[2:].astype(int) if "d" in calendar else np.arange(1,len(calendar)+1)
    assert calendar.day.is_unique and calendar.date.is_unique
    calendar=calendar[calendar.day<=1969].sort_values("day").copy()
    assert calendar.day.tolist()==list(range(1,1970))
    calendar["event_flag"]=calendar.event_name_1.notna().astype(int)|calendar.event_name_2.notna().astype(int)
    calendar["month"]=calendar.date.str[:7]
    calendar[["day","date","wm_yr_wk","weekday","month","event_flag","snap_CA","snap_TX","snap_WI"]].to_csv(DATA/"calendar_clean.csv",index=False)
    prices=[]
    for chunk in pd.read_csv(DATA/"sell_prices.csv",chunksize=500_000,dtype={"sell_price":"float64"}):
        match=chunk[chunk.item_id.isin(items)]
        if len(match): prices.append(match)
    prices=pd.concat(prices,ignore_index=True)
    assert not prices.duplicated(["store_id","item_id","wm_yr_wk"]).any()
    assert (prices.sell_price>0).all()
    prices["price_cents"]=(prices.sell_price*100).round().astype("int32")
    prices=prices.drop(columns="sell_price")
    prices.to_csv(DATA/"prices_clean.csv",index=False)
    vals=wide[days].to_numpy(dtype=np.int32)
    n,k=vals.shape
    history=pd.DataFrame({"series_id":np.repeat(dims.series_id.to_numpy(),k),
        "day":np.tile(np.arange(1,k+1,dtype=np.int32),n),"units":vals.ravel()})
    history=history.merge(dims[["series_id","store_id","item_id"]],on="series_id",validate="many_to_one")
    history=history.merge(calendar[["day","wm_yr_wk"]],on="day",validate="many_to_one")
    history=history.merge(prices,on=["store_id","item_id","wm_yr_wk"],how="left",validate="many_to_one")
    missing_positive=int(((history.units>0)&history.price_cents.isna()).sum())
    if missing_positive: raise ValueError(f"{missing_positive} positive sales without price")
    history["revenue_cents"]=history.units.astype("int64")*history.price_cents.fillna(0).astype("int64")
    assert len(history)==n*k and int(history.units.sum())==int(vals.sum())
    history["price_cents"]=history.price_cents.astype("Int32")
    history[["series_id","day","units","price_cents","revenue_cents"]].to_csv(DATA/"fact_sales.csv",index=False)
    qc={"source_series":total_source_series,"selected_products":len(items),"selected_series":n,
        "stores":int(dims.store_id.nunique()),"departments":int(dims.dept_id.nunique()),
        "history_days":k,"daily_fact_rows":len(history),"total_units":int(history.units.sum()),
        "revenue_cents":int(history.revenue_cents.sum()),"missing_price_positive_sales":missing_positive,
        "zero_sales_missing_price":int(history.price_cents.isna().sum()),"selection_days":[RANK_START,RANK_END],
        "history_start":calendar.date.iloc[0],"history_end":calendar.loc[calendar.day==1941,"date"].iloc[0]}
    (OUT/"data_quality.json").write_text(json.dumps(qc,indent=2))
    print(json.dumps(qc,indent=2),flush=True)

if __name__=="__main__": prepare()



