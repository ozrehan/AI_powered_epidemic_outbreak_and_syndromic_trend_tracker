# Project structure — map of every folder and file

Status key: ✅ done · 🟡 ready, needs a live run on the laptop · ⬜ not built yet

## Top level

| Path | What it is | Status |
|---|---|---|
| `README.md` | Project front page: what it does, stack, data, results, limits, next steps | ✅ |
| `PROJECT-STRUCTURE.md` | This file | ✅ |
| `requirements.txt` | Python packages (pinned where verified; backend packages unpinned) | ✅ |
| `.gitignore` | Git must not track data files, passwords, `pgdata`, checkpoints | ✅ |
| `data/` | Datasets (see below) | ✅ |
| `proofs/` | PDFs and charts shown as proof | ✅ |
| `docs/` | `RESULTS.md`, `ARCHITECTURE.md` | ✅ |
| `build/` | The build, day by day | ✅ / ⬜ (see below) |

## `data/`

| File | What it is | Status |
|---|---|---|
| `epiclim_clean.csv` | Cleaned EpiClim, 8,984 rows, 796,427 cases — **the file the models use** (MD5 `0e89a886ad162a9a136ad761259dbbe4`) | ✅ |
| `epiclim_final_data.csv` | Original download, 8,985 rows (MD5 `a6c961b95a454226e4720ae1745f9f16`, matches Zenodo) | ✅ |
| `nipah_outbreaks_india.csv` | Nipah history, 11 outbreaks, 113 cases, 78 deaths | ✅ |
| `README.md` | Dataset notes: source, cleaning steps, known gaps | ✅ |

## `proofs/`

| File | What it is | Status |
|---|---|---|
| `rajya-sabha-q439-nipah.pdf` | Parliament reply — official Nipah numbers | ✅ |
| `who-don634-telangana-nipah.pdf` | WHO report, Telangana Nipah outbreak, Dec 2026 | ✅ |
| `dengue-cases-by-year.png` | Chart from the real cleaned CSV (2015 peak: 105,475 cases) | ✅ |
| `hmis-itemwise-2010-11-november.csv` | HMIS November 2010–11 file (data.gov.in) | ✅ |
| `aikosh-nov.html`, `aikosh-page.html`, `datagov-nov.html`, `who-don634-telangana-nipah.html`, `who-article.txt`, `who-don634-extracted.txt`, `versions.json` | Saved copies of the source pages, for checking | ✅ |

## `docs/`

| File | What it is | Status |
|---|---|---|
| `RESULTS.md` | Day 1 + Day 2 results, test setup, verdict, Day 3 test queries | ✅ |
| `ARCHITECTURE.md` | Text diagram of how the parts fit together | ✅ |
| `BED-SOURCES.md` | Bed totals and their sources; HMIS has no bed counts | ✅ |
| `PROJECT-QA.md` | Project questions and one-line answers | ✅ |
| `FINAL-TEST.md` | Day 7 final end-to-end test: every step re-run, pass/fail, still-missing list | ✅ |

## `build/`

| Path | What it is | Status |
|---|---|---|
| `DAY-1-PLAN.md` | Day 1 plan (Maharashtra dengue, Prophet baseline) | ✅ |
| `database.zip` | Zip of the `database/` folder, for sending to the laptop | ✅ |
| `notebooks/day1_prophet_dengue_maharashtra.ipynb` | Day 1 — Prophet. 2021 MAE 14.1, 2022 MAE 5.9 | ✅ |
| `notebooks/day1_prophet_dengue_maharashtra_colab.ipynb` | Same, with the data path changed for Colab | ✅ |
| `notebooks/day1_prophet_dengue_maharashtra_executed.ipynb` | Day 1 with all outputs saved | ✅ |
| `notebooks/day1_forecast_plot.png` | Day 1 forecast vs actual graph | ✅ |
| `notebooks/day1_run_plot.py` | Script that re-ran Day 1 and made the plot | ✅ |
| `notebooks/day2_xgboost_dengue_maharashtra.ipynb` | Day 2 — XGBoost. 2021 MAE 14.6, 2022 MAE 17.4 | ✅ |
| `notebooks/day2_xgboost_dengue_maharashtra_colab.ipynb` | Same, with the data path changed for Colab | ✅ |
| `notebooks/day2_xgboost_dengue_maharashtra_executed.ipynb` | Day 2 with all outputs saved | ✅ |
| `notebooks/day2_forecast_plot.png` | Day 2 forecast vs actual graph | ✅ |
| `database/schema.sql` | 5 tables: `cases_weekly`, `forecasts`, `model_runs`, `hospitals`, `alerts` | ✅ |
| `database/seed_forecasts.sql` | The 4 real model-run scores into `model_runs` | ✅ |
| `database/load_data.py` | Loads the CSVs into the database (`--dry-run` first) | ✅ |
| `database/docker-compose.yml` | TimescaleDB PostgreSQL 16 in Docker | ✅ |
| `database/test_queries.sql` | 4 checks with expected results | ✅ |
| `database/README.md` | Day 3 step-by-step for Windows / VS Code | ✅ |
| `backend/README.md` | Day 4 FastAPI backend: 7 APIs, CSV-fallback mode tested live (Day 7 re-ran it: forecast -10.6, -8.0, -2.1, 0.2). Postgres mode still untested live | ✅ |
| `backend/main.py`, `database.py`, `forecasting.py`, `models.py` | The backend itself | ✅ |
| `frontend/README.md` | Day 5 React dashboard: one page, all numbers from the backend. `npm run build` passes (Day 7 re-ran it). Browser render not tested live | ✅ |
| `frontend/src/`, `frontend/dist/` | The dashboard code + built output | ✅ |
| `nipah/nipah_aes_detection.py` | Day 6 Nipah AES early warning: flags 44 clusters in 17 districts (re-run Day 7, exit 0) | ✅ |
| `nipah/contact_monitoring_template.csv` | 21-day contact monitoring template (example rows only) | ✅ |
| `nipah/README.md` | Day 6 notes: rule, limits (Telangana has 0 AES rows; data ends Jan 2022) | ✅ |

## What is still NOT proper level

1. **Backend and frontend are built and tested in CSV-fallback / build mode** (Days 4–5, re-checked Day 7). What is still untested live: the backend's Postgres mode, and the dashboard in a real browser.
2. **No live Postgres run yet** — the database was verified against SQLite, not
   real PostgreSQL. The laptop run (`docker compose up` + test queries) is
   still to be done and its numbers compared with `docs/RESULTS.md`.
3. **Tests exist** — backend pytest suites in `build/backend/tests/`
   (alerts, bed alerts, hardening, title features, Twilio, and endpoint
   regressions in `test_endpoints.py`, which needs a loaded Postgres),
   `db/tests/test_load.py`, `scripts/e2e_test.py` and
   `scripts/title_e2e_part2.py`. Verified 27 Dec 2026 on the ozrehan
   fork: 139 backend + 14 db tests passed, e2e 38 + 31 passed.
4. **Git repo** — on GitHub (vaishnavi861 upstream, ozrehan fork).
5. **No SHAP yet** — the stack lists SHAP (explain each alert), but neither
   notebook uses it yet. Add it on Day 2 follow-up or Day 4.
6. **No real bed-count source** — HMIS has no bed numbers (see README.md,
   Honest limits). The "beds needed" number is an estimate until a real
   source is found. (`/beds?state=India` 404 found Day 7 is fixed: it
   returns the India total 818,661 with beds-needed null, because
   forecasts are per state. Regression test in
   `build/backend/tests/test_endpoints.py`.)
7. **Nipah track is built (Day 6)** — AES clusters (44 in 17 districts),
   risk-map coordinates and contact-tracing template. Still a backtest on
   data ending Jan 2022, not live surveillance: Telangana has zero AES rows,
   so it could never have caught the Dec 2026 outbreak.
