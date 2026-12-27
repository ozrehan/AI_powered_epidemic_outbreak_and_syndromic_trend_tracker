# Architecture — how the parts fit together

Plain words first: data goes in on the left, a forecast and an alert come
out on the right. Each box below is one piece, and the Day that builds it.

```
  Data sources                Cleaning                Models
 ┌──────────────┐           ┌──────────────┐       ┌──────────────────┐
 │ EpiClim      │           │ epiclim_     │       │ Prophet (Day 1)  │
 │ (IDSP weekly │──────────▶│ clean.csv    │──────▶│  season pattern  │
 │ district     │           │ 8,984 rows   │       ├──────────────────┤
 │ reports)     │           └──────────────┘       │ XGBoost (Day 2)  │
 ├──────────────┤                                  │  rain + temp     │
 │ HMIS 2010-11 │                                  └──────┬───────────┘
 │ (hospital    │                                         │
 │ services)    │                                         ▼
 └──────┬───────┘                              ┌──────────────────┐
        │                                      │ Database (Day 3) │
        └─────────────────────────────────────▶│ PostgreSQL +     │
                                               │ TimescaleDB      │
                                               │ cases, forecasts,│
                                               │ model runs, beds,│
                                               │ alerts           │
                                               └──────┬───────────┘
                                                      │
                         ┌────────────────────────────┼────────────────────────────┐
                         ▼                            ▼                            ▼
              ┌──────────────────┐         ┌──────────────────┐         ┌──────────────────┐
              │ Backend (Day 4)  │         │ Dashboard (Day 5)│         │ Nipah track      │
              │ FastAPI          │────────▶│ React + TypeScript│         │ (Day 6)          │
              │ forecast, trend, │  APIs   │ trend graph,     │         │ AES clusters,    │
              │ beds, alerts     │         │ heatmap, beds,   │         │ risk map, contact│
              │                  │         │ surge alerts     │         │ tracing, isolation│
              └──────────────────┘         └──────────────────┘         │ beds readiness   │
                                                                         └──────────────────┘
```

## One line per box

| Box | Purpose | Built |
|---|---|---|
| Data sources | The raw facts: weekly disease reports (EpiClim/IDSP) and hospital service numbers (HMIS) | Done (fixed 20 Dec 2026) |
| Cleaning | Turn "1st week" text into real dates, merge duplicate disease names, drop 1 bad row → `epiclim_clean.csv` | Done |
| Prophet | Forecasts from the season pattern — dengue rising every monsoon | Day 1 — done |
| XGBoost | Forecasts from last week's cases + rain + temperature; second opinion to Prophet | Day 2 — done |
| Database | One place for all data, so the backend asks questions instead of reading CSVs | Day 3 — done (files ready; live Postgres run still to confirm on the laptop) |
| Backend | FastAPI: 4 APIs — forecast, district trend, bed capacity, alerts | Day 4 — not built yet |
| Dashboard | React: one page with trend graph, district heatmap, bed capacity, surge alerts | Day 5 — not built yet |
| Nipah track | Event-based early warning, not forecasting: AES cluster rule, risk map, contact tracing, isolation-bed readiness | Day 6 — not built yet |
| Alerts | Fires when a forecast crosses its limit; SMS / email / in-app (Redis for fast delivery) | Day 4 (backend writes them) + Day 5 (dashboard shows them) |

## How a forecast travels through the system

1. EpiClim rows land in `cases_weekly` (Day 3).
2. Prophet/XGBoost train on the weekly series and write predictions to
   `forecasts`, with their test scores in `model_runs` (Day 1, 2, 4).
3. The backend (Day 4) reads `forecasts`, works out "beds needed" from the
   forecast plus the HMIS baseline, and writes an `alerts` row when the
   forecast crosses its limit.
4. The dashboard (Day 5) shows the trend, the heatmap, the beds and the alert.
5. Separately, the Nipah track (Day 6) watches AES clusters in
   `cases_weekly` — a spike can flag a possible Nipah outbreak before lab
   confirmation — and shows the risk map and the contacts to monitor.

## What is deliberately NOT in the system

- No live bed-occupancy feed: none exists publicly. Beds needed is an
  estimate from forecast cases, said openly.
- No Nipah forecasting: 113 cases in 25 years cannot train a forecaster.
- No real patient data: only district-level weekly counts.
