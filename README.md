# Supply Chain Intelligence & Demand Forecasting
End-to-end retail analytics case study | Python · PostgreSQL · LightGBM · Power BI

## Business objective
Use historical sales to understand product and store performance, forecast demand for the next 28 days, and evaluate how assumed supply lead times affect reorder requirements. This is a portfolio case study using the M5 Walmart historical forecasting dataset, not a production inventory system.

## Project results

| Metric | Result |
|---|---:|
| Original M5 item-store series | 30,490 |
| Selected SKU-store series | 700 (70 products, 10 stores, 7 departments) |
| Daily historical records | 1,358,700 |
| Historical units sold | 10,093,720 |
| Sales value estimated from weekly sell prices | $18,299,064.69 |
| Holdout SKU-store-day forecasts | 19,600 |
| LightGBM WAPE | 43.87% |
| Seasonal baseline WAPE | 47.33% |
| LightGBM MAE / RMSE | 3.86 / 6.44 units |
| 28-day LightGBM plan, rounded | 173,399 units |

The model reduced weighted absolute percentage error by 3.46 percentage points (about 7.3% relative to the seasonal baseline). WAPE is **error, not accuracy**; lower is better. Aggregate demand curves can look accurate while individual SKU forecasts still have substantial errors. No leaderboard score or production performance is claimed.

### Business findings
- FOODS_3 has the highest historical revenue in the chosen sample and the lowest departmental holdout LightGBM WAPE (26.28%). HOBBIES_2 has the highest WAPE (108.99%); its low volume makes percentage-based error difficult to interpret. Low-volume products may warrant a separate intermittent-demand model.
- The forecast estimates 173,399 units over the next 28 historical competition days, compared with 172,380 actually sold in the preceding 28 days. These are historical dates, not a current demand prediction.
- Under the assumed seven-day stock scenario, 329 SKU-store pairs are below projected lead-time demand. A 14-day lead time raises this to 699 pairs. These are **simulated shortage risks**, not actual stockouts.
- A 7-day lead-time scenario suggests 14,345 order units across the selected series; 14 days suggests 64,034 and 21 days 113,374, with no inbound purchase orders assumed. These scenario outputs illustrate sensitivity, not actual purchase recommendations.

## Architecture
```mermaid
flowchart LR
 A[M5 sales, prices, calendar] --> B[Python cleaning and validation]
 B --> C[(PostgreSQL warehouse)]
 B --> D[Lag-safe feature pipeline]
 D --> E[LightGBM and seasonal benchmark]
 E --> F[Holdout validation and future forecast]
 F --> G[Inventory scenario engine]
 F --> C
 G --> C
 C --> H[SQL analytical views]
 H --> I[Power BI model and DAX]
 I --> J[Four-page dashboard]
```

## Dashboard
The local Desktop build includes a portable Power BI file, `powerbi/report/Supply Chain Intelligence.pbix`. It contains imported SQL summaries and requires no Power BI sign-in or database credentials to display. The PBIP report source supports version-controlled editing.

**Executive overview:** historical revenue, units, monthly trend, department and store comparisons.

![Executive Overview](outputs/dashboard/Executive%20Overview.png)

**Demand forecast:** holdout and future demand curves, WAPE, RMSE, side-by-side baseline comparison and category filters.

![Demand Forecast](outputs/dashboard/Demand%20Forecast.png)

**Inventory planning:** change lead times (7, 14, 21 days) to compare projected shortfall risk, safety stock and reorder quantity. KPI cards default to seven days when no single scenario is selected.

![Inventory Planning](outputs/dashboard/Inventory%20Planning.png)

**Product and store:** trailing-year revenue, trailing 28-day units, store and department filters.

![Product and Store](outputs/dashboard/Product%20%26%20Store.png)

![Exploratory analysis](outputs/eda.png)

## Technical design

### Dataset and scope
The M5 competition contains 3,049 distinct items sold across ten stores in California, Texas and Wisconsin. This project selected the ten highest-volume items per department using only days 1521–1885 (before evaluation), including each selected item in all ten stores. It retains all 1,941 historical days for those 700 series. This is a stratified high-volume sample, not the complete dataset or a random sample of Walmart sales.

- Historical: January 29, 2011 – May 22, 2016.
- Model validation: April 25 – May 22, 2016.
- Forecast: May 23 – June 19, 2016.
- Source day identifiers are present in the Kaggle calendar; the organizer's repackaged calendar omits them, so consecutive dates are validated and mapped to day numbers.
- Weekly price data is joined by store, item and calendar week. Missing prices on zero-sales days are retained; positive sales must have a price. Integer cents prevent reconciliation drift.

### Forecasting method
Train a global LightGBM Poisson regressor on 730 days (511,000 observations), ending before the 28-day holdout. Features include product/store categories, calendar events, SNAP flags, weekday/month, demand lags 28/35/42/49/56, rolling means and variability computed from demand at least 28 days old, and lagged price. Thus no future observed demand or price is used. A seasonal benchmark averages the same weekday at lags 28, 35, 42 and 49.

Both methods are evaluated at the SKU-store-day grain on the same 19,600 rows using:
- MAE = mean absolute error
- RMSE = root mean squared error
- WAPE = sum absolute error / sum actual units
- Bias = sum(prediction - actual) / sum actual units

The lower-WAPE method is selected for planning. The LightGBM model is refit through day 1941 and predicts 28 future days, using only lagged historical observations. A separate untouched future test is not reported; model selection on the holdout should not be mistaken for independent final test performance.

### Inventory scenario logic
M5 contains no observed stock, replenishment orders, lead times or service levels. For each SKU-store pair:
- Assumed on-hand = rounded-up 7 × trailing 56-day mean units.
- Lead-time demand = sum of forecast units over a 7-, 14- or 21-day horizon.
- Safety stock = ceil(1.645 × trailing daily-demand standard deviation × sqrt(lead time)).
- Reorder point = ceil(lead-time demand + safety stock).
- Suggested quantity = max(0, reorder point − assumed on-hand).
- At risk = assumed on-hand < forecast lead-time demand.

The normal-approximation safety multiplier is illustrative and is not a calibrated 95% service-level guarantee. Inventory policies may need demand intermittency, service-level calibration, supplier constraints, unit economics, order cycles and actual inventory data.

## Repository
```
src/prepare_data.py           # Schema checks, stratified SKU selection, price join
src/feature_engineering.py    # Leakage-aware demand features
src/train_forecast.py         # Training, baseline, holdout, predictions
src/inventory_planning.py     # Scenario calculations
src/load_postgres.py          # SQL warehouse, COPIES, reconciliation, exports
src/eda.py                    # Exploratory and model comparison charts
src/build_powerbi.py          # Reproducible imported Power BI model and PBIR visuals
sql/01_schema.sql             # Product, store, calendar, sales, forecast, inventory facts
sql/02_views.sql              # Analytical views for reporting
sql/03_analysis.sql           # Eight analytics investigations (CTEs, window functions)
tests/test_analytics.py        # Metrics and inventory test cases
powerbi/                      # DAX and report layout
outputs/                      # Verified results and dashboard screenshots
data/                         # Local inputs and transformed data (ignored)
models/                       # Local trained model (ignored)
```

## Reproduce on Windows
1. Install Python 3.10+, PostgreSQL and Power BI Desktop. Download M5's calendar, sales_train_evaluation and sell_prices CSVs from the competition page or organizer release into `data/`. The code also accepts the public Nixtla `m5.zip` repackaging.
2. Open this folder in VS Code and run:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src/prepare_data.py
python src/train_forecast.py
python src/inventory_planning.py
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGUSER = "postgres"
python src/load_postgres.py
python src/eda.py
python -m unittest discover -s tests -v
python src/build_powerbi.py
```
Enter the PostgreSQL password only in the private runtime prompt. The loader creates the dedicated database `supply_chain_intelligence` and checks exact record, unit, sales-value and forecast-error totals against Python. Repeated runs with the same inputs reuse the warehouse and update forecast/scenario records. For a change to sample definition or data source, use a separately named database after reviewing the changes.

3. Open `powerbi/report/Supply Chain Intelligence.pbip` and choose **Refresh now** if prompted; the generator embeds the SQL summaries in the report's local imported model. Save a local PBIX using File > Save as > Browse this device > Power BI file. The local completed Desktop copy already contains this PBIX.

### Public repository packaging
The public-ready ZIP includes code, report layout, DAX, metrics, aggregate graphical screenshots and instructions, but intentionally excludes the original competition files, row-level data, trained model, SQL CSV snapshots and PBIX/embedded semantic model. Rebuild the model locally using the steps above. This avoids redistributing underlying competition data or credentials while keeping the project reproducible. No Power BI Cloud publication is needed.

## Sources & limitations
- [M5 Forecasting — Accuracy (Kaggle)](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data)
- [M5 competition organizers' public release](https://github.com/Mcompetitions/M5-methods) and [Nixtla ZIP repackaging of the organizer release](https://github.com/Nixtla/m5-forecasts). The original M5 competition dataset was obtained from this publicly distributed repackaging; competition files were validated by archive CRC and CSV schema.
- Makridakis, Spiliotis and Assimakopoulos (2022), *M5 accuracy competition: Results, findings, and conclusions*, International Journal of Forecasting, doi:10.1016/j.ijforecast.2021.11.013.

Respect the original data-use terms. This case study does not claim full Walmart coverage, actual receipts/revenue after returns, realized inventory costs, current forecasts, or an independently calibrated stock service level. Future work: multiple rolling origins, probabilistic intervals, hierarchical evaluation including WRMSSE, separate intermittent-demand baselines, and an actual cost-sensitive replenishment policy.

