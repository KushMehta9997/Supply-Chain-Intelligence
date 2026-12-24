"""Scenario engine, not a claim about observed inventory or operational savings."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
DATA,OUT=ROOT/"data",ROOT/"outputs"

def compute(history, predictions, lead, z=1.645):
    demand=predictions[predictions.day<=1941+lead].groupby("series_id").planned.sum()
    mean=history.groupby("series_id").units.mean()
    std=history.groupby("series_id").units.std().fillna(0)
    # Assume on-hand equals one historical week of mean demand; no inbound orders.
    on_hand=np.ceil(7*mean)
    safety=np.ceil(z*std*np.sqrt(lead))
    expected=demand.reindex(mean.index)
    reorder=np.ceil(expected+safety)
    order=np.maximum(0,reorder-on_hand)
    return pd.DataFrame({"lead_days":lead,"assumed_on_hand":on_hand,"safety_stock":safety,"lead_demand":expected,
                         "reorder_point":reorder,"recommended_order":order,"at_risk":(on_hand<expected).astype(int)})

def main():
    history=pd.read_csv(DATA/"fact_sales.csv",usecols=["series_id","day","units"])
    history=history[history.day>=1941-55]
    pred=pd.read_csv(DATA/"forecast_detail.csv")
    pred=pred[pred.phase.eq("Forecast")]
    dims=pd.read_csv(DATA/"series.csv").set_index("series_id")
    plans=pd.concat([compute(history,pred,lead).join(dims) for lead in (7,14,21)]).reset_index()
    plans.to_csv(DATA/"inventory_scenarios.csv",index=False)
    summary=plans.groupby("lead_days").agg(series=("series_id","count"),at_risk=("at_risk","sum"),recommended_units=("recommended_order","sum"),safety_units=("safety_stock","sum")).reset_index()
    summary.to_csv(OUT/"inventory_scenario_summary.csv",index=False)
    print(summary.to_string(index=False))

if __name__=="__main__": main()

