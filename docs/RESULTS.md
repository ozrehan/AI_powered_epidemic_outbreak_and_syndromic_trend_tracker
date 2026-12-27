# Results — Day 1, Day 2 and Day 3 (verified numbers only)

## The question

For Maharashtra dengue, weekly: how well can we forecast next weeks' cases,
and which model should be the main forecaster?

## Test setup (same for both models, so the comparison is fair)

- **Data:** `data/epiclim_clean.csv` — Maharashtra, disease = Dengue only.
  378 district-rows, 10,548 cases.
- **Weekly series:** districts added up into one number per week.
  215 weeks had reported cases; missing weeks filled with 0
  ("no outbreak reported that week"). Total: **662 regular weeks**,
  2009-09-14 to 2022-05-16.
- **Main test:** train on 2009–2021 (642 weeks), test on 2022 (20 weeks).
- **Extra check:** train up to 2020 (586 weeks for XGBoost; 590 for Prophet
  before lag rows are dropped), test the whole of 2021 (52 weeks).
  This is the number to quote — 2022 is thin (see Limits).
- **Error used:** MAE (mean absolute error) and RMSE, in cases per week.
  Lower is better.

## Day 1 — Prophet

- Model: Prophet, yearly seasonality on, weekly/daily seasonality off.
  It learns the season pattern — dengue rising every monsoon.
- Notebook: `build/notebooks/day1_prophet_dengue_maharashtra.ipynb`
  (Colab copy: `..._colab.ipynb`; run with outputs: `..._executed.ipynb`;
  plot: `day1_forecast_plot.png`)

| Test | MAE | RMSE |
|---|---|---|
| 2021 (52 weeks) | **14.1** | **20.4** |
| 2022 (20 weeks) | **5.9** | **8.6** |

2022 actual cases were mostly 0 — only 3 weeks had cases (11, 9, 33 = 53 total).

## Day 2 — XGBoost

- Model: `XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05,
  subsample=0.8, colsample_bytree=0.8, random_state=42)`.
- Features — **past weeks only, no leakage:** last week's cases (`y_lag1`),
  cases 2 and 4 weeks ago (`y_lag2`, `y_lag4`), last week's rain
  (`preci_lag1`), last week's temperature (`temp_lag1`), and the month.
  After dropping the first weeks with no lags: **658 rows**.
- Notebook: `build/notebooks/day2_xgboost_dengue_maharashtra.ipynb`
  (Colab copy and executed copy alongside it; plot: `day2_forecast_plot.png`)

| Test | MAE | RMSE |
|---|---|---|
| 2021 (52 weeks) | **14.6** | **21.4** |
| 2022 (20 weeks) | **17.4** | **22.5** |

Top features (main 2022 model): last week's cases 0.222, last week's rain
0.176, last week's temperature 0.172, cases 4 weeks ago 0.160, cases 2 weeks
ago 0.136, month 0.134. Last week's cases matter most; weather helps, but
not enough to beat the season curve.

## Verdict

**Prophet is the main forecaster. XGBoost is a second opinion.**

- 2021: Prophet better by only 0.5 cases/week (14.1 vs 14.6) — almost tied.
- 2022: Prophet clearly better (5.9 vs 17.4). XGBoost guessed 22–55 cases
  in quiet weeks when the real number was 0, because it has no yearly
  season curve — it only sees last week.
- XGBoost's one plus: it never predicts negative cases. Prophet goes down
  to −10.6 in quiet weeks.

Both notebooks were run in Google Colab on 23 Dec 2026
and gave these exact numbers — the Colab run matches the local run.

## Day 3 — Database test queries and expected results

Database: PostgreSQL 16 + TimescaleDB (Docker). Tables are created by
`build/database/schema.sql`; the 4 model scores are seeded by
`build/database/seed_forecasts.sql`; data is loaded by
`build/database/load_data.py`. Full steps: `build/database/README.md`.

| # | Query | Expected result |
|---|---|---|
| Q1 | Maharashtra dengue, all years | **378 rows, 10,548 cases** |
| Q2 | Maharashtra dengue, last 52 weeks (weekly rows) | **23 rows, 459 cases** |
| Q3 | `model_runs` comparison | **4 rows**: Prophet 2021 MAE 14.1 / RMSE 20.4; Prophet 2022 MAE 5.9 / RMSE 8.6; XGBoost 2021 MAE 14.6 / RMSE 21.4; XGBoost 2022 MAE 17.4 / RMSE 22.5 |
| Q4 | Weekly Maharashtra dengue, all of 2021 (52 Mondays, 0-filled) | **52 rows, 465 cases** — matches the Day 1 notebook exactly |

Load totals: `cases_weekly` 8,984 rows (796,427 cases in total);
`hospitals` 133,464 rows; `forecasts` and `alerts` start empty by design
(Day 4 fills them).

**Note on verification:** there is no Postgres or Docker in the sandbox
where this was built, so the load logic and all 4 test queries were run
against SQLite with the same data, and the SQL files were parse-checked.
The numbers above are the real numbers from the CSVs. The live Postgres
run (Docker + `create_hypertable`) still has to be confirmed on the laptop
— run Step 6 in `build/database/README.md` and compare with this table.

## Limits (do not hide these)

1. 2022 is thin: 3 weeks with cases, 53 total. Judge on 2021.
2. Prophet predicts negative cases in quiet weeks (down to −10.6).
3. XGBoost has no season curve, so it over-guesses in quiet weeks.
4. HMIS has no bed counts and no districts (state-level service volumes,
   2010–11) — "beds needed" is estimated from forecast cases, never measured.
5. 2020 has only 151 rows (COVID disrupted reporting); deaths missing in
   71.6% of rows — models predict cases, not deaths.
6. EpiClim has duplicate reports: 1,096 rows sit in 496 groups sharing the
   same (date, state, district, disease). The database uses a surrogate `id`.
