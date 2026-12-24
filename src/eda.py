"""Explore seasonal sales, departmental model errors and inventory scenarios."""
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs"

def main():
    m=pd.read_csv(OUT/"monthly_sales.csv")
    f=pd.read_csv(OUT/"forecast_daily.csv")
    s=pd.read_csv(OUT/"inventory_scenario_summary.csv")
    perf=pd.read_csv(OUT/"analysis_04.csv").sort_values("model_wape")
    month=m.groupby("month").revenue.sum()
    daily=f.groupby("date")[["actual_units","planned_units"]].sum(min_count=1)
    plt.style.use("seaborn-v0_8-whitegrid")
    fig,ax=plt.subplots(2,2,figsize=(15,8),constrained_layout=True)
    fig.suptitle("Supply chain intelligence | M5 case study",fontsize=18,fontweight="bold",color="#173B4A")
    ax[0,0].plot(pd.to_datetime(month.index),month/1e6,color="#147D83",lw=2)
    ax[0,0].set(title="Monthly sales value (selected products)",ylabel="USD millions")
    ax[0,1].plot(pd.to_datetime(daily.index),daily.actual_units,label="Observed holdout",color="#147D83")
    ax[0,1].plot(pd.to_datetime(daily.index),daily.planned_units,label="LightGBM plan",color="#D78F31")
    ax[0,1].axvline(pd.Timestamp("2016-05-22"),ls="--",color="gray",lw=1)
    ax[0,1].set(title="Demand validation and next 28 days",ylabel="Units per day");ax[0,1].legend()
    x=np.arange(len(perf))
    ax[1,0].bar(x-.18,perf.model_wape*100,.36,color="#147D83",label="LightGBM")
    ax[1,0].bar(x+.18,perf.baseline_wape*100,.36,color="#D78F31",label="Seasonal")
    ax[1,0].set_xticks(x,perf.dept_id,rotation=25,ha="right");ax[1,0].set(title="Holdout WAPE by department",ylabel="WAPE (%)");ax[1,0].legend()
    ax[1,1].bar(s.lead_days.astype(str)+" days",s.at_risk,color="#D78F31")
    ax[1,1].set(title="Simulated SKU-store stock risk",ylabel="Pairs (out of 700)",ylim=(0,780))
    for i,v in enumerate(s.at_risk):ax[1,1].text(i,v+15,str(v),ha="center")
    fig.savefig(OUT/"eda.png",dpi=180,bbox_inches="tight")
    plt.close(fig)

if __name__=="__main__": main()

