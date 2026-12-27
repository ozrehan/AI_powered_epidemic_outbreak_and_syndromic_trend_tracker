# Day 1 — Wednesday 23 December 2026
Goal for tomorrow: one working Prophet forecast, not a full app.

## What we do first
1. Aggregate EpiClim dengue cases by week for ONE state (Maharashtra confirmed on 2026-12-22: 378 district-rows, 10,548 cases, 2009-2022 — the most dengue data in the file; Telangana has only 47 rows, too thin to train on). After adding districts together: 215 weeks with reported cases, filled out to 662 regular weeks (missing weeks = 0, no outbreak reported). Note: only 3 weeks in 2022 had reported cases (53 cases), so also run the 2021 full-year check in the notebook.
2. Build a baseline Prophet notebook: train on 2009-2021, test on 2022, plot forecast vs actual. Starter notebook ready: `notebooks/day1_prophet_dengue_maharashtra.ipynb` (prepared 2026-12-22 evening, data-prep steps verified against the cleaned CSV).
3. Report the error honestly (backtesting) — that number is what a reviewer will ask for.

## Already ready
- Clean data: workspace/iomp-project/data/epiclim_clean.csv (8,984 rows)
- Build guide: see the project docs in docs/
- Stack (proposed, not yet confirmed): React + TypeScript, Flutter, FastAPI, Prophet + XGBoost + SHAP, PostgreSQL + TimescaleDB, Redis

## After Day 1
Day 2: add XGBoost with rain/temperature, compare with Prophet.
Then: FastAPI backend + dashboard, then Nipah AES early-warning track.
