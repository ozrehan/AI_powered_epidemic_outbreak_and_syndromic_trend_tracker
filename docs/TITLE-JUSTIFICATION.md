# Justifying the title — "AI-Powered Epidemic Outbreak & Syndromic Trend Tracker"

Live check on Render, 27 December 2026: backend https://epidemic-backend-istm.onrender.com
- `GET /trend?state=Maharashtra&disease=Dengue&weeks=1` → 10,548 cases, 662 weeks available
- `GET /data-status` → data ends 2022-05-16, database mode postgres
- `GET /api/v2/outbreaks` → 44 AES clusters, as_of 2022-06-13
- `GET /api/v2/syndromes` → Diarrhoeal 5,896 rows / 383,054 cases; Febrile 2,977 rows; Neurological/AES 111 rows

## 1. AI-Powered — a real model, not a label

The product uses a gradient-boosting outbreak-probability model,
`hgb_outbreak_prob_v1`, trained from the database, not a notebook.
It predicts the probability that a district-disease pair has a
reported outbreak in the next 2 weeks.

Pooled backtest 2018–2022: PR-AUC 0.0476, recall@20 0.122,
precision@20 0.087 — about 1 in 11 alerts real. It beats every
baseline on PR-AUC, but its absolute skill is low, and the screen
says so. It is live at `GET /forecast2` and `GET /api/v2/risk-map`,
with a plain-words reason for each forecast — "Why this forecast —
the model's inputs, in words" — not a SHAP value, and the UI says so.

Prophet and XGBoost were the prototype models. They lose to
predicting zero on Maharashtra dengue (2021 MAE: zero 8.94,
Prophet 14.1), so they are not the product AI, and they get only
one honest line in About the data.

## 2. Epidemic Outbreak — it detects outbreaks

Three ways, not just old case counts:
- Clinic counts above baseline: Watch, Warning, Urgent, with a
  lifecycle new → acknowledged → investigating → closed / false alarm
- Forecast probability above 0.10 raises an alert
- AES cluster rule for Nipah early warning: 44 flagged clusters in
  17 districts, biggest Muzaffarpur, Bihar, week 2012-06-11,
  341 cases vs baseline 19.1 — flagged "investigate", never "confirmed"

`GET /api/v2/outbreaks` lists them in one timeline, with a filter
by state, disease and status. On the live Render database it
returns 44 AES clusters; forecast and clinic alerts appear there
once they are raised on that database.

## 3. Syndromic — it tracks syndromes, not just named diseases

The 10 disease labels are grouped into syndromes, from the data only:
- Diarrhoeal: ADD, Acute Gastroenteritis, Cholera — 5,896 rows, 383,054 cases
- Febrile (vector-borne fever): Dengue, Chikungunya, Malaria,
  Dengue + Chikungunya, Dengue + Malaria, Fever of unknown origin — 2,977 rows
- Neurological / AES (brain fever): Acute Encephalitis Syndrome — 111 rows, 3,848 cases

The Report form offers "Fever (syndrome), Diarrhoea (syndrome),
Brain fever / AES (syndrome) — before diagnosis", so a clinic can
report a syndrome before a lab confirms a disease. The Syndromes
screen shows the weekly trend per syndrome, rising / falling /
stable, with a spike flag.

Respiratory is deliberately absent: no respiratory label exists in
the data, and COVID is not in the file (0 rows). A respiratory
trend would be invented, so the screen says so instead.

## 4. Trend Tracker — it tracks trends over time, with dates

- `GET /trend` gives the weekly series per state, district and
  disease, 662 weeks for Maharashtra dengue, with a trend chart
  and a 12-week spark in the district panel
- The home map has a time slider and a risk map dated by week
- Every number shows its source and date, and stale data is
  labelled stale: "STALE — 13 Jun 2022"

District trends are matched case-insensitively, so an uppercase
state from the map no longer 404s. Where the map name and the
data name genuinely differ (Ahmadnagar vs Ahmednagar), the panel
falls back to the state trend and labels it as a state trend,
never as the district trend.

## What the title does NOT claim

- No 2026 forecast: newest case data is 13 June 2022 (last
  Maharashtra dengue week 16 May 2022). The model forecasts the
  next 2 weeks from the latest date it has.
- No corona prediction: the dataset has zero COVID rows.
- No live bed availability: free beds are hospital-reported only,
  with a timestamp. State totals are real Health Dynamics of
  India data, 2024-25 India 10,31,914 beds, Maharashtra 73,466,
  Telangana 29,063, as on 31 March 2025 — state totals only,
  never split across districts.
- No real SMS or email sent: alerts run in test mode only.

Full audit: `docs/TITLE-CHECK.md`. Screenshots 81–87.
