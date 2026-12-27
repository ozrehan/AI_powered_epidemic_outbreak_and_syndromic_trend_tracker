# SHAP notes — XGBoost alert explanations (verified live, 24 Dec 2026)

How it works: `GET /alerts/xgboost-check` and `POST /alerts/check`
run the Day 2 XGBoost model on the latest real week and explain
that prediction with SHAP (`shap.TreeExplainer`). The alert itself
is raised by OBSERVED cases (latest week > 2x the mean of the 4
weeks before it), not by the XGBoost prediction — the model is a
second opinion, and its prediction is shown next to the actual
even when it is wrong.

Model (exactly the verified Day 2 model — see
`build/notebooks/day2_xgboost_dengue_maharashtra.ipynb`):
`XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.05,
subsample=0.8, colsample_bytree=0.8, random_state=42)`, trained on
lag-feature rows with year <= 2021. Features (all from past weeks
only, no leakage): `y_lag1, y_lag2, y_lag4, preci_lag1, temp_lag1,
month`. SHAP method: `shap.TreeExplainer`, shap 0.54.1 with
xgboost 3.5.0 — installed and run live in the sandbox. If SHAP
cannot be imported at runtime, the code falls back to XGBoost's
own feature-importance values and says so in the response
(`"explanation_method": "xgboost-feature-importance (fallback —
SHAP unavailable)"`); the fallback path was tested by simulating
a missing `shap` module and returns top-3 importances correctly.

The model is deliberately NOT retrained on the fly. Retraining on
all data including the thin 2022 tail was tested and gave unstable
one-step predictions (4.1 cases predicted for the week after a
120-case week). So the model stays fixed to the verified Day 2
training, and its misses are reported, not hidden.

## Sample alert 1 — the TEST week (synthetic, after ingest)

Week **2022-05-23**, Maharashtra dengue. TEST data from
`test_ingest_high_week.csv` — 120 cases, NOT real. Observed-surge
rule: latest 120 cases vs prior-4-week average 10.5, threshold
21.0 → **alert raised**. (The Prophet forecast rule did NOT
cross: biggest forecast week 0.2 vs threshold 81.0 — the TEST week
itself pushed the last-4-week average to 40.5.)

- XGBoost prediction for that week: **12.1 cases** vs actual 120
  → the model UNDER-predicted the surge by ~108 cases.
- SHAP base value: **28.5** (the model's average prediction).
- Top-3 reasons (exact values from the live API):
  1. **temperature last week** (`temp_lag1`): 312.1 K (about 39 C),
     SHAP **-8.95** cases — pulled the prediction down.
  2. **cases last week** (`y_lag1`): 33 cases, SHAP **+6.96** cases
     — pushed the prediction up.
  3. **rain last week** (`preci_lag1`): 0.012, SHAP **-5.21** cases
     — pulled the prediction down.
- Full SHAP values for that week (same model and feature row;
  top-3 verified identical via the live API): y_lag1 +6.96,
  y_lag2 -3.66, y_lag4 -1.81, preci_lag1 -5.21, temp_lag1 -8.95,
  month -3.76. (Sums with the base value to the 12.1 prediction.)
- Reason string on the saved alert: "Cases jumped to 120 in the
  week of 2022-05-23, vs an average of 10.5 in the 4 weeks before
  (threshold 21.0). XGBoost predicted 12.1 cases for that week
  (actual 120). Strongest driver: temperature last week was
  312.1 K (about 39 C), which pulled the prediction down by 8.95
  cases."

## Sample alert 2 — a REAL high week (before ingest)

Week **2022-05-16**, Maharashtra dengue, real data. Observed-surge
rule: latest 33 cases vs prior-4-week average 2.2, threshold 4.5
→ alert raised (the surge was already visible in the real data
before any TEST file). Recorded from the live API before ingest.

- XGBoost prediction for that week: **103.2 cases** vs actual 33
  → the model OVER-predicted this week (opposite error to the
  TEST week).
- SHAP base value: **28.5**.
- Top-3 reasons (exact values from the live API):
  1. **temperature last week** (`temp_lag1`): 319.8 K (about 47 C),
     SHAP **+93.07** cases — pushed the prediction up. That
     319.8 K weekly mean temperature is an extreme value in the
     real file and it dominates this prediction; the model is
     very sensitive to it.
  2. **cases last week** (`y_lag1`): 9 cases, SHAP **-11.12** cases
     — pulled the prediction down.
  3. **rain last week** (`preci_lag1`): 0.000, SHAP **-8.98** cases
     — pulled the prediction down.
- Full SHAP values: y_lag1 -11.12, y_lag2 -1.99, y_lag4 +0.90,
  preci_lag1 -8.98, temp_lag1 +93.07, month +2.78.
- Reason string: "Cases jumped to 33 in the week of 2022-05-16,
  vs an average of 2.2 in the 4 weeks before (threshold 4.5).
  XGBoost predicted 103.2 cases for that week (actual 33).
  Strongest driver: temperature last week was 319.8 K (about
  47 C), which pushed the prediction up by 93.07 cases."

## What this means (honest read)

- SHAP works and the reasons are real, but the XGBoost model is
  unreliable on edge weeks: it predicted 103.2 for a 33-case week
  and 12.1 for a 120-case week. That is why it is a second opinion
  and Prophet stays the main forecaster, and why the alert is
  raised by observed cases, not by this model.
- Feature importances of the Day 2 model, re-run in this sandbox
  (xgboost 3.5.0): y_lag1 0.214, preci_lag1 0.210, temp_lag1 0.168,
  y_lag4 0.167, month 0.141, y_lag2 0.100. (The Day 2 notebook
  reported 0.222 / 0.176 / 0.172 for the top three — same order,
  slightly different values under the newer xgboost version.)
- The TEST-week numbers above are from synthetic data and must
  never be cited as real cases.
