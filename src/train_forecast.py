"""Train/test on chronological cuts; refit on all observed data for the next 28 days."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from feature_engineering import make_features, FEATURES, CAT

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs"
MODEL=ROOT/"models"
CUTOFF=1913
HORIZON=28

def metrics(y,p):
    y,p=np.asarray(y,dtype=float),np.asarray(p,dtype=float)
    err=p-y
    return {"MAE":float(np.abs(err).mean()),"RMSE":float(np.sqrt((err**2).mean())),
        "WAPE":float(np.abs(err).sum()/y.sum()) if y.sum() else None,
        "bias":float(err.sum()/y.sum()) if y.sum() else None}

def fit(f,end):
    train=f[(f.day<=end)&(f.day>max(84,end-730))].copy()
    m=LGBMRegressor(objective="poisson",n_estimators=180,learning_rate=.075,num_leaves=31,
                    min_child_samples=75,subsample=.9,subsample_freq=1,colsample_bytree=.9,
                    random_state=42,n_jobs=4,verbosity=-1)
    m.fit(train[FEATURES],train.units,categorical_feature=CAT)
    print(f"Trained through day {end}: {len(train):,} rows",flush=True)
    return m

def main():
    f=make_features()
    assert f.loc[f.day>1941,"units"].isna().all()
    validation=f[(f.day>CUTOFF)&(f.day<=CUTOFF+HORIZON)].copy()
    assert validation.baseline.notna().all()
    m=fit(f,CUTOFF)
    validation["lightgbm"]=np.clip(m.predict(validation[FEATURES]),0,None)
    vm=metrics(validation.units,validation.lightgbm); bm=metrics(validation.units,validation.baseline)
    method="LightGBM" if vm["WAPE"]<=bm["WAPE"] else "Seasonal baseline"
    results={"holdout_days":[1914,1941],"holdout_dates":[validation.date.min(),validation.date.max()],
             "holdout_rows":len(validation),"lightgbm":vm,"seasonal_baseline":bm,"planning_method":method,
             "evaluation_grain":"SKU-store-day","train_window_days":730,"forecast_days":[1942,1969]}
    final=fit(f,1941)
    final.booster_.save_model(str(MODEL/"lightgbm.txt"))
    imp=pd.DataFrame({"feature":FEATURES,"gain":final.booster_.feature_importance(importance_type="gain")}).sort_values("gain",ascending=False)
    imp.to_csv(OUT/"feature_importance.csv",index=False)
    future=f[f.day>1941].copy()
    future["lightgbm"]=np.clip(final.predict(future[FEATURES]),0,None)
    assert future.baseline.notna().all() and len(future)==28*f.series_id.nunique()
    frame=pd.concat([validation.assign(phase="Holdout"),future.assign(phase="Forecast")],ignore_index=True)
    frame["planned"]=frame.lightgbm if method=="LightGBM" else frame.baseline
    frame["abs_error_model"]=(frame.lightgbm-frame.units).abs()
    frame["abs_error_baseline"]=(frame.baseline-frame.units).abs()
    frame["squared_error_model"]=(frame.lightgbm-frame.units)**2
    frame["squared_error_baseline"]=(frame.baseline-frame.units)**2
    cols=["series_id","day","date","store_id","state_id","dept_id","cat_id","item_id","phase","units","lightgbm","baseline","planned","abs_error_model","abs_error_baseline","squared_error_model","squared_error_baseline"]
    frame[cols].to_csv(ROOT/"data"/"forecast_detail.csv",index=False)
    (OUT/"model_metrics.json").write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2),flush=True)

if __name__=="__main__": main()

