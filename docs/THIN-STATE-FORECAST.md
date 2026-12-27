# Thin-state forecasts — pooled model (Limit 6)

**Status: built and verified in the sandbox on 2026-12-25. NOT wired into the
API yet (`main.py` has no endpoint for it), and NOT as reliable as the
Maharashtra single-state forecast. Read the backtest table before using
any number from it.**

## The problem

Only 5 states have ≥ 100 raw dengue reports and can carry their own forecast
model: Maharashtra (378), Tamil Nadu (220), Karnataka (190), Kerala (168),
West Bengal (150). Every other state is too thin. Thin states include:

| State | Raw reports | Total cases | Last observed week |
|---|---|---|---|
| Uttar Pradesh | 57 | 9,769 | 2021-11-15 |
| Telangana | 47 | 2,530 | 2022-03-07 |
| Bihar | 34 | 9,501 | 2019-12-16 |
| Delhi | 18 | 80,452 | 2019-11-25 |
| Andhra Pradesh | 15 | 596 | 2019-07-01 |
| Gujarat | 13 | 804 | 2022-05-02 |

Delhi is the trap: 80,452 cases sounds like a lot of data, but it is 18 rows —
a handful of enormous single-week spikes (15,254 cases in the week of
2015-11-02). That is not a series you can forecast from.

## Method — pooled XGBoost, state as a feature

File: `build/backend/pooled_forecast.py`. `build/backend/forecasting.py`
(the single-state Prophet logic) was **not edited**.

1. **State-level weekly series.** All districts summed per state per week,
   then re-indexed onto a full Monday grid with missing weeks filled with
   0 cases. The raw file only has rows for weeks with reported cases — the
   same step Day 1 did for Maharashtra (215 weeks with cases → 662 regular
   weeks). Without the zero-fill, "no report" would silently look like
   "no week".
2. **One pooled model for all states.** A single XGBoost trained on every
   state's weekly series at once, with the state as a one-hot feature. A
   thin state borrows the lag pattern learned from the data-rich states,
   and the one-hot column lets the model learn a per-state level.
3. **Features are lag-only (no leakage)**, same spirit as Day 2: cases 1, 2
   and 4 weeks ago, the 4-week rolling mean of lagged cases, last week's
   mean rainfall and temperature, the month, and the state.
4. **Model choice — XGBoost, core API.** Prophet was considered for a pooled
   model with state regressors and rejected: Prophet is **not installed in
   this sandbox** (`import prophet` fails), so a pooled Prophet could not
   have been run or verified here. XGBoost was the model actually run and
   verified. The **core API** (`xgb.train` / `DMatrix`) is used, not the
   sklearn wrapper (`XGBRegressor`): the wrapper imports scipy, and the
   scipy pip installs needs numpy ≥ 2 while the backend pins
   `pandas == 2.1.4`, which needs numpy 1.26 — the two cannot coexist in
   one environment. The core API needs only numpy + pandas, so it runs on
   the exact pinned stack. Same trees, same settings as Day 2 (300 rounds,
   depth 3, eta 0.05, subsample 0.8, colsample 0.8). Only new dependency:
   `xgboost` (already in `build/backend/requirements.txt`).
5. **Recursive 4-week forecast.** `forecast_thin_state(state, disease)`
   predicts one week, feeds that prediction back as the lag for the next
   week, and so on. The forecast starts the week after the state's **last
   observed week**, and that date is returned — Bihar's data ends
   2019-12-16, so a Bihar "forecast" starts in December 2019. It is stale,
   and the output says so.
6. **Uncertainty interval.** Prediction ± 1.96 × sigma, lower bound clipped
   at 0 (XGBoost never predicts negative cases). Sigma is the standard
   deviation of that state's own training residuals when the state has
   ≥ 30 training weeks, otherwise the pooled residual sigma across all
   states. The intervals are **wide on purpose** — see the backtest.

## Refusal rule

**States with fewer than 20 raw reports get NO forecast.**
`forecast_thin_state` raises `ValueError` naming the row count. Verified
refusals:

- Delhi — 18 raw reports → refused (despite 80,452 cases)
- Gujarat — 13 raw reports → refused
- Andhra Pradesh — 15 raw reports → also refused by the same rule

A huge case total does not rescue a state. Collect more weekly reports
first. States with ≥ 100 reports already have their own single-state model
and should use `forecasting.py`, not this pooled fallback.

## Labelling

Every forecast carries the label:

> **"Limited data — high uncertainty, use with caution"**

plus the number of raw reports it is based on, the last observed week, and
the forecast start date. **A pooled forecast must never be presented as
equally reliable as the Maharashtra single-state forecast** (Prophet 2021
MAE 14.1 / RMSE 20.4). The backtest below is why.

## Backtest — honest numbers

One-step-ahead, same method as Day 2 (features use **actual** past weeks, so
this measures the model, not the compounding error of a recursive forecast —
the real 4-week recursive forecast is **weaker** than these numbers).
Train pooled up to 2020, test the whole of 2021 on the full weekly grid
(zeros filled). Bihar has no 2021 data at all, so it is train to 2018 /
test 2019 instead. Test weeks are fewer than 52 for UP (46) and Bihar (50)
because their series end before the test window ends (UP 2021-11-15,
Bihar 2019-12-16).

| State | Test period | Test weeks | Actual cases | MAE | RMSE | Verdict |
|---|---|---|---|---|---|---|
| Telangana | 2021 | 52 | 17 | **3.4** | **3.4** | Looks good, means nothing: 50 of 52 weeks were 0 |
| Uttar Pradesh | 2021 | 46 | 7,034 | **160.8** | **851.0** | **Bad. Missed the outbreak completely** |
| Maharashtra (control) | 2021 | 52 | 465 | **10.5** | **16.7** | Better than Prophet's MAE 14.1 — see caveat |
| Bihar | 2019 | 50 | 118 | **5.9** | **11.6** | Low only because 2019 was mostly zeros; missed the 75-case week (predicted 3.8) |

Secondary check (train to 2021, test 2022 — thin year, few weeks):
Maharashtra 2022 MAE 4.6 / RMSE 7.5 (20 weeks, 53 cases);
Telangana 2022 MAE 2.4 / RMSE 2.5 (10 weeks, 6 cases).

**Say it plainly:**

- **Uttar Pradesh is the failure that matters.** In the week of 2021-08-30
  UP reported **5,768 cases**; the pooled model predicted **36.4**. It also
  predicted 0.0 for the 32-case week right after, then 144.1 and 263.8 for
  weeks with 11 and 200 cases. The model cannot anticipate an outbreak
  spike — it has never seen one coming in a thin state, because thin states
  have almost no spikes in their training data. RMSE 851.0 is the honest
  summary: one missed spike dominates everything.
- **The low MAE on Telangana and Bihar is flattery, not skill.** When 50 of
  52 weeks are zero, predicting a small constant (~2.6–3.9 cases) gives a
  small MAE while telling you nothing. The model is essentially a low
  constant in quiet weeks.
- **Maharashtra control — read the caveat.** Pooled MAE 10.5 beats the
  single-state Prophet (14.1) and single-state XGBoost (14.6) on 2021, and
  pooled RMSE 16.7 beats Prophet's 20.4. That is real, but it is a
  quiet-year effect: 2021 Maharashtra was mostly zeros with small spikes,
  and a low constant wins MAE there. It does **not** mean the pooled model
  is better in general, and it does **not** make pooled forecasts for thin
  states reliable — UP proves the opposite. Keep Prophet as the main
  forecaster for the five forecastable states.

## Verified forecast outputs (standalone run)

Run with: `PYTHONPATH=<user-site> python3 -m build.backend.pooled_forecast`
from the repo root (the `PYTHONPATH` is sandbox-only; on a laptop with a
normal `pip install xgboost`, plain `python -m build.backend.pooled_forecast`
works). Full output saved at `build/backend/pooled_run_output.txt`.
Data file untouched: md5 `0e89a886ad162a9a136ad761259dbbe4` before and after.

- **Telangana** — 47 reports, 2,530 cases, last week 2022-03-07, forecast
  from 2022-03-14, sigma 38.7:
  2022-03-14: **2.8 [0.0 – 78.6]**; 2022-03-21: **2.8 [0.0 – 78.6]**;
  2022-03-28: **2.8 [0.0 – 78.6]**; 2022-04-04: **3.5 [0.0 – 79.3]**.
  The point forecast says ~3 cases; the interval says anything up to ~79.
  The interval is the honest part.
- **Uttar Pradesh** — 57 reports, 9,769 cases, last week 2021-11-15,
  forecast from 2021-11-22, sigma 174.9:
  2021-11-22: **26.3 [0.0 – 369.2]**; 2021-11-29: **24.7 [0.0 – 367.5]**;
  2021-12-06: **24.7 [0.0 – 367.5]**; 2021-12-13: **24.7 [0.0 – 367.5]**.
- **Bihar** — 34 reports, 9,501 cases, last week 2019-12-16, forecast from
  **2019-12-23 (stale — data ends in 2019)**, sigma 105.7:
  2019-12-23: **4.9 [0.0 – 212.2]**; 2019-12-30: **4.3 [0.0 – 211.6]**;
  2020-01-06: **11.6 [0.0 – 218.9]**; 2020-01-13: **14.2 [0.0 – 221.4]**.
- **Delhi** — **refused**, 18 raw reports (< 20).
- **Gujarat** — **refused**, 13 raw reports (< 20).
- **Maharashtra (control)** — 378 reports, 10,548 cases, last week
  2022-05-16, forecast from 2022-05-23, sigma 73.7:
  2022-05-23: **14.4 [0.0 – 159.0]**; 2022-05-30: **10.8 [0.0 – 155.4]**;
  2022-06-06: **9.6 [0.0 – 154.1]**; 2022-06-13: **9.6 [0.0 – 154.1]**.
  Shown only as a control — Maharashtra should use its own Prophet model,
  not this. Note how wide the pooled interval is even for Maharashtra
  (±~145) versus the single-state forecast.

## What is still not reliable

- **Outbreak spikes in thin states.** The pooled model missed UP's 5,768-case
  week by a factor of ~158. It must never be used to say "no outbreak coming"
  in a thin state. The alert system (`POST /alerts/check`, threshold-based)
  is the outbreak detector; this forecast is not.
- **Intervals are wider than the forecastable states' already-wide ones.**
  West Bengal's single-state forecast range was already −512 to +278; pooled
  intervals are wider still (e.g. UP ±343, Bihar ±207, Maharashtra-pooled
  ±145). A point forecast of "26 cases" with an interval of 0–369 is barely
  a forecast — say that to anyone who asks.
- **Stale states.** Bihar's data ends in 2019, Delhi's and Andhra Pradesh's
  in 2019. No model fixes data that stopped. Bihar's forecast is a
  2019 forecast, not a current one.
- **The recursive 4-week forecast is weaker than the backtest.** The backtest
  is one-step-ahead with true lags; the live forecast feeds its own
  predictions back, so errors compound. No multi-step backtest was run.
- **Only dengue was tested.** The module takes a `disease` argument, but no
  other disease was backtested. Do not assume it works for e.g. cholera or
  AES without the same check.
- **Not wired into the API.** There is no endpoint yet; `main.py` is
  untouched. Wiring it in means adding a route that returns the label, the
  row count, the interval and the refusal — never just the point forecast.
- **Weather features are state means.** Rainfall/temperature are averaged
  across the state's reported districts each week, and zero-filled weeks
  use the state mean. That is crude; district weather was available in
  Day 2 but not used at state level.
- **Environment note.** Verified with xgboost 3.5.0 + pandas 2.1.4 +
  numpy 1.26.4. On a fresh laptop install, `pip install xgboost` is the
  only new requirement (already in `build/backend/requirements.txt`).
  `scikit-learn` is **not** needed for this module.
