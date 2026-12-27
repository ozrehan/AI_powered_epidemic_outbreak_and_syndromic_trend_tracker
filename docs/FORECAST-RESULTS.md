# Stage 2 — Honest forecasting: outbreak probability in the next 2 weeks

Status: **backtest run for real, 2026-12-25. Shipped model: `hgb_outbreak_prob_v1`
(HistGradientBoostingClassifier, lagged reporting features only).**

## 1. What is being predicted

**Target:** for each district-disease pair, the probability that a **REPORTED
outbreak** occurs in the **next 2 weeks** — i.e. at least one reported row
(cases > 0) for that district-disease in the next 2 weeks. This definition
is used consistently everywhere in Stage 2 (features, backtest, stored
forecasts, API).

## 2. Data and honesty rules

| Item | Value |
|---|---|
| Source file | `data/epiclim_clean.csv` |
| MD5 | `0e89a886ad162a9a136ad761259dbbe4` |
| Rows (reported outbreak-weeks) | 8,984 |
| Date range | 2008-12-29 to 2022-06-13 |
| States / UTs | 36 |
| District-disease pairs | 1,796 (795 state-district pairs × 10 disease labels) |
| Diseases | Acute Diarrhoeal Disease, Acute Encephalitis Syndrome, Acute Gastroenteritis, Chikungunya, Cholera, Dengue, Dengue + Chikungunya, Dengue + Malaria, Fever of unknown origin, Malaria |
| Latest available date (`as_of`) | **2022-06-13** — every forecast carries this; old data is never shown as current |

Rules applied, and why:

- **These are REPORTED outbreaks, not a complete case count.** A week with
  no report means **UNKNOWN, never zero**. The Day 1/2 zero-filling mistake
  is not repeated: no feature imputes unobserved cases as 0.
- Features describe the **reporting record only** — was a report filed, how
  many reports, how long since the last report, reported case sums over
  past windows. "0 reports in the past 4 weeks" is a fact about reporting,
  not a claim that 0 cases occurred.
- **Temp / preci / LAI are NOT used.** Their aggregation is unconfirmed and
  they cannot be combined with live weather. Only lagged reporting features
  plus calendar/season features are used.
- **No future information:** every feature for forecast week *t* uses
  reports with week ≤ *t* only. The target uses reports in (*t*, *t*+2w].
- Prophet / XGBoost **regression are NOT reused.** On the old task they lost
  to predicting zero on Maharashtra dengue (MAE 2021: zero 8.94 vs Prophet
  14.1; 2022: zero 2.65 vs Prophet 5.9). Stage 2 is a different task
  (probability of a reported outbreak), and the models below are judged on
  that task only.

## 3. Models compared

| Model | What it does |
|---|---|
| `baseline_always_zero` | Always predicts "no outbreak" (score 0). |
| `baseline_last_week` | Predicts outbreak iff a report was filed last week. |
| `baseline_season_rate` | Same-season historical rate: fraction of the same ISO calendar weeks in past years with a report. |
| `hgb_outbreak_prob_v1` | **Shipped.** sklearn `HistGradientBoostingClassifier` (scikit-learn 1.10.0; XGBoost was not installed, so it was not used). Features: lagged report indicators at 1/2/4/8/52 weeks; report counts and reported-case sums over past 4/8/52 weeks; weeks since last report (capped 156); district-disease historical rate; same-season rate; month, ISO week, sin/cos of week-of-year. Hyperparameters: `max_iter=300, learning_rate=0.06, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0, random_state=42`. |

## 4. Backtest design (rolling origin)

- **Origins:** 2018-01-01, 2019-01-01, 2020-01-01, 2021-01-01, 2022-01-01.
- For each origin: train on all feature rows with forecast week + 2 weeks
  ≤ origin; test on forecast weeks in [origin, origin + 52 weeks) with a
  knowable target (forecast week + 2 weeks ≤ 2022-06-13). The 2022 origin
  therefore has only 22 test weeks (data ends 2022-06-13).
- **Operating point (fixed): top 20 district-diseases per week** by score.
  Recall@20 = share of that week's real reported outbreaks caught by the
  20 alerts; precision@20 = share of the 20 alerts that were real.
- Metrics: PR-AUC (average precision), Brier score, recall@20, precision@20.
- Prevalence of the target in the full panel: **1.26%** (15,912 positives /
  1,258,996 rows). A random ranker scores PR-AUC ≈ prevalence.

Run: `python build/notebooks/stage2_outbreak_probability.py`
(pandas 3.1.2, scikit-learn 1.10.0; installed in a venv for the run —
`/tmp/stage2_venv` — because the system Python had neither. No Postgres
was needed or used.) Runtime ≈ 7.3 minutes. Full output:
`build/notebooks/stage2_results.json`.

## 5. Results (real numbers)

### 5.1 Per-origin results

| Origin | Model | Test rows | Positives | Test weeks | PR-AUC | Brier | Recall@20 | Precision@20 |
|---|---|---|---|---|---|---|---|---|
| 2018-01-01 | **hgb_outbreak_prob_v1** | 93,392 | 1,063 | 52 | **0.0533** | **0.0111** | **0.097** | **0.099** |
| 2018-01-01 | baseline_always_zero | 93,392 | 1,063 | 52 | 0.0114 † | 0.0114 | 0.023 ‡ | 0.023 ‡ |
| 2018-01-01 | baseline_last_week | 93,392 | 1,063 | 52 | 0.0163 | 0.0161 | 0.064 | 0.065 |
| 2018-01-01 | baseline_season_rate | 93,392 | 1,063 | 52 | 0.0150 | 0.0120 | 0.033 | 0.034 |
| 2019-01-01 | **hgb_outbreak_prob_v1** | 93,392 | 1,203 | 52 | **0.0500** | **0.0125** | **0.072** | **0.084** |
| 2019-01-01 | baseline_always_zero | 93,392 | 1,203 | 52 | 0.0129 † | 0.0129 | 0.017 ‡ | 0.019 ‡ |
| 2019-01-01 | baseline_last_week | 93,392 | 1,203 | 52 | 0.0163 | 0.0185 | 0.049 | 0.057 |
| 2019-01-01 | baseline_season_rate | 93,392 | 1,203 | 52 | 0.0171 | 0.0133 | 0.030 | 0.035 |
| 2020-01-01 | **hgb_outbreak_prob_v1** | 93,392 | 284 | 52 | **0.0097** | 0.0032 | **0.120** | **0.033** |
| 2020-01-01 | baseline_always_zero | 93,392 | 284 | 52 | 0.0030 † | **0.0030** | 0.000 | 0.000 |
| 2020-01-01 | baseline_last_week | 93,392 | 284 | 52 | 0.0039 | 0.0044 | 0.021 | 0.006 |
| 2020-01-01 | baseline_season_rate | 93,392 | 284 | 52 | 0.0041 | 0.0038 | 0.035 | 0.010 |
| 2021-01-01 | **hgb_outbreak_prob_v1** | 93,392 | 678 | 52 | **0.0649** | **0.0070** | **0.177** | **0.115** |
| 2021-01-01 | baseline_always_zero | 93,392 | 678 | 52 | 0.0073 † | 0.0073 | 0.010 ‡ | 0.007 ‡ |
| 2021-01-01 | baseline_last_week | 93,392 | 678 | 52 | 0.0150 | 0.0102 | 0.071 | 0.046 |
| 2021-01-01 | baseline_season_rate | 93,392 | 678 | 52 | 0.0107 | 0.0077 | 0.034 | 0.022 |
| 2022-01-01 | **hgb_outbreak_prob_v1** | 39,512 | 324 | 22 | **0.0773** | **0.0079** | **0.170** | **0.125** |
| 2022-01-01 | baseline_always_zero | 39,512 | 324 | 22 | 0.0082 † | 0.0082 | 0.006 ‡ | 0.005 ‡ |
| 2022-01-01 | baseline_last_week | 39,512 | 324 | 22 | 0.0139 | 0.0103 | 0.046 | 0.034 |
| 2022-01-01 | baseline_season_rate | 39,512 | 324 | 22 | 0.0132 | 0.0083 | 0.037 | 0.027 |

† PR-AUC is undefined for a constant score; the value shown is the
prevalence (what a random ranker scores).
‡ The always-zero baseline issues no alerts in practice. Its recall/precision
@20 here are an artefact of tie-breaking (all scores equal, so the top 20
are picked alphabetically) and are meaningless — in real use they are 0.

### 5.2 Pooled across origins (test-row-weighted mean)

| Model | PR-AUC | Brier | Recall@20 | Precision@20 | Test rows | Positives |
|---|---|---|---|---|---|---|
| **hgb_outbreak_prob_v1** | **0.0476** | **0.0084** | **0.122** | **0.087** | 413,080 | 3,552 |
| baseline_always_zero | 0.0086 † | 0.0086 | 0.012 ‡ | 0.012 ‡ | 413,080 | 3,552 |
| baseline_last_week | 0.0130 | 0.0121 | 0.051 | 0.043 | 413,080 | 3,552 |
| baseline_season_rate | 0.0118 | 0.0091 | 0.033 | 0.025 | 413,080 | 3,552 |

## 6. Shipped model and why

**Ship `hgb_outbreak_prob_v1`.** It beats every baseline on PR-AUC at
**all five origins** (roughly 3–9× the prevalence, vs ~1–2× for the
baselines), on recall@20 and precision@20 at all five origins, and on
Brier pooled (0.0084 vs 0.0086) and at 4 of 5 origins. No baseline wins
anywhere except Brier at the 2020 origin, where always-zero wins
(0.0030 vs 0.0032) — see §7.

**But the absolute skill is low, and that is the honest headline:**

- Pooled PR-AUC **0.048** (prevalence 0.0086): the model ranks real
  outbreaks ~5× better than chance, but most pairs it ranks highly still
  do not report an outbreak.
- At the fixed operating point (top 20 alerts/week): **precision@20 0.087**
  — about **1 in 11 alerts** is followed by a reported outbreak in the
  next 2 weeks; **recall@20 0.122** — about **1 in 8** reported outbreaks
  is caught by the 20 alerts.
- The probabilities themselves are small: in the live forecast from
  2022-06-13 the highest probability of any pair is 0.19 and the mean is
  0.013. These are calibrated-ish probabilities of a rare event, not
  confident predictions. Do not present them as "will outbreak".

## 7. What is unverified / known weaknesses

1. **2020 reporting collapse.** Test positives fall to 284 in 2020 (vs
   1,063–1,203 in 2018–2019) — reported outbreaks nearly vanish that year,
   almost certainly a COVID-era reporting disruption, not a real absence
   of disease. The model is slightly miscalibrated that year (Brier worse
   than always-zero). The target is *reported* outbreaks, so a reporting
   collapse looks like a disease collapse; nothing in the data can fix
   that.
2. **2022 test window is short** (22 weeks, 324 positives) because the
   file ends 2022-06-13. The 2022 origin numbers are the least certain.
3. **Reporting ≠ disease.** A district that never reports will never be
   predicted, however much disease it has. The model predicts *reporting*,
   and the docs/API must say so.
4. **Temp / preci / LAI unused** (aggregation unconfirmed — see §2).
   Weather-driven skill, if any, is untested.
5. **No live data.** The file ends 2022-06-13, so every "live" forecast
   from this file is a June 2022 forecast. Until a live feed exists, the
   API must surface `as_of_date` prominently and must not imply the
   forecast is current.
6. **No Postgres run.** The backtest ran on the CSV in the sandbox; the
   migration (`db/migrations/004_forecast_results.sql`) and
   `store_results()` have not been run against a live database.
7. **Calibration not tuned.** Probabilities come straight from the
   classifier; no isotonic/Platt recalibration was fitted or tested.
8. **XGBoost not evaluated.** It was not installed in the sandbox, so
   HistGradientBoostingClassifier was used instead. The task only requires
   gradient boosting; the choice is recorded, not claimed to be optimal.

## 8. Live forecast from the latest date (for the record)

Trained on all knowable data, forecast week **2022-06-13**, horizon 2
weeks (to 2022-06-27), `as_of_date` 2022-06-13,
source `EpiClim epiclim_clean.csv`. 1,796 pairs scored; mean p = 0.0133,
max p = 0.1923. Top 10:

| District-disease | Probability |
|---|---|
| Madhya Pradesh, Morena — Acute Diarrhoeal Disease | 0.192 |
| Jharkhand, West Singhbhum — Acute Diarrhoeal Disease | 0.191 |
| Maharashtra, Nagpur — Acute Diarrhoeal Disease | 0.187 |
| Kerala, Ernakulam — Dengue | 0.185 |
| Maharashtra, Satara — Chikungunya | 0.183 |
| Jharkhand, East Singhbhum — Acute Diarrhoeal Disease | 0.177 |
| Maharashtra, Gadchiroli — Malaria | 0.172 |
| Punjab, Patiala — Acute Diarrhoeal Disease | 0.171 |
| Chhattisgarh, Balod — Acute Diarrhoeal Disease | 0.169 |
| Karnataka, Kalaburagi — Acute Diarrhoeal Disease | 0.159 |

These are June 2022 probabilities. They are stale by construction and
must not be shown as current without their `as_of_date`.

## 9. Files delivered (Stage 2 only)

| File | What it is |
|---|---|
| `db/migrations/004_forecast_results.sql` | Creates `forecast_results` (model_name, district_id, state_ut, district, disease, forecast_date, horizon_weeks, probability, as_of_date, source) and `backtest_results` (model_name, origin_date, pr_auc, brier, recall, precision, alerts_per_week, notes). |
| `build/backend/forecast2.py` | Clean module: `load_reports`, `build_features`, `train_model`, `predict_proba`, `predict_next_2_weeks`, `baseline_scores`, `store_results`, `district_id`. Importable without a database (no DB import at module load; `store_results` takes a caller-supplied connection). |
| `build/notebooks/stage2_outbreak_probability.py` | The backtest script that produced every number above; writes `build/notebooks/stage2_results.json`. |
| `build/notebooks/stage2_results.json` | Machine-readable per-origin + pooled results and the live top-10. |
| `docs/FORECAST-RESULTS.md` | This file. |

No other files were touched: `main.py`, `database.py`, setup scripts,
auth, alerts, frontend and other migrations are unchanged.

## 10. API / wiring contract for the coordinator

**Suggested endpoint:** `GET /forecast2?state=<state>&top=<n>` (defaults:
all states, `top=20`).

**Backend calls, in order:**

```python
import forecast2

reports = forecast2.load_reports("data/epiclim_clean.csv")
forecasts = forecast2.predict_next_2_weeks(reports)  # trains on all data; ~1-2 min
# forecasts: DataFrame, one row per district-disease pair (1,796 rows),
# sorted by probability desc. Columns:
#   pair, state_ut, district, disease, probability,
#   forecast_date (date), horizon_weeks (=2), as_of_date (date), source (str)
# district_id for storage/API: forecast2.district_id(state_ut, district)
#   -> "State|District" (district names repeat across states).
```

**Response row (JSON):**

```json
{
  "district_id": "Maharashtra|Nagpur",
  "state_ut": "Maharashtra",
  "district": "Nagpur",
  "disease": "Acute Diarrhoeal Disease",
  "forecast_date": "2022-06-13",
  "horizon_weeks": 2,
  "probability": 0.187,
  "as_of_date": "2022-06-13",
  "source": "EpiClim epiclim_clean.csv"
}
```

**Rules the backend must follow:**

1. Always return `as_of_date` and `source` with every forecast; never
   cache or re-serve old forecasts as if current. If the source file is
   stale, the response still says so via `as_of_date`.
2. `probability` is the probability of a **reported** outbreak in the next
   2 weeks — label it that way in the UI, not "outbreak probability".
3. Default `top` is 20 per week (the backtested operating point). Do not
   silently change the alert count — precision/recall above only hold at
   top 20.
4. Persisting is optional: run `db/migrations/004_forecast_results.sql`
   once, then call
   `forecast2.store_results(conn, forecasts, backtest_df)` with a
   psycopg connection. `backtest_df` must have columns
   `model_name, origin_date, pr_auc, brier, recall, precision,
   alerts_per_week, notes` (see `stage2_results.json` → `per_origin`).
5. `forecast2.py` must stay importable without a database; do not add a
   DB import to it. The existing `main.py` / `forecasting.py` (Prophet
   regression) are untouched and are **not** part of Stage 2.
