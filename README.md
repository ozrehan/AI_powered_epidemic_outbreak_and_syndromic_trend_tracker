# AI-Powered Epidemic Outbreak & Syndromic Trend Tracker

## 🔗 Live links

- **Live frontend:** https://epidemic-frontend-zjod.onrender.com
- **Live backend:** https://epidemic-backend-ojze.onrender.com
- **GitHub repo (this fork):** https://github.com/ozrehan/AI_powered_epidemic_outbreak_and_syndromic_trend_tracker
- **Upstream (original):** https://github.com/vaishnavi861/AI_powered_epidemic_outbreak_and_syndromic_trend_tracker

> **Honest data note:** built-in case data is IDSP district data
> 2009–2022, latest week **13 Jun 2022**. The Upload & Forecast
> page's 2026 projection is a labelled jury demo computed only
> from an uploaded CSV (demo sample = historical data, not real
> 2026 counts). Free-tier hosting: the backend sleeps after
> ~15 minutes idle, so the first load can be slow.


A project for public-health surveillance in India. One system that
watches disease trends, forecasts surges, and warns hospitals before
beds run out — and the title is literal: a gradient-boosting model
gives the probability of a *reported* outbreak in the next 2 weeks
per district-disease, with plain-language reasons for each forecast;
outbreaks are detected from clinic counts, forecasts and AES
clusters and listed on an Outbreaks timeline; syndromes (fever,
diarrhoea, brain fever) are tracked weekly before diagnosis; trends
are shown with dates, direction and freshness. What each word
means in this product, with proof, is in `docs/TITLE-CHECK.md`.
Newest case-series data is June 2022; IDSP event backfill is in
progress (see `docs/IDSP-BACKFILL.md`).

- **Domain:** Public Health Surveillance AI
- **Target:** A prototype tested on real data in a field-like environment

## What the system does, in 5 plain lines

1. It reads weekly disease reports for every district in India — the
   newest case-series data is June 2022 (EpiClim); IDSP outbreak
   *events* are now fetched automatically (Wayback snapshots of the
   public NCDC weekly PDFs), newest event week 2026-W38, see
   `docs/IDSP-BACKFILL.md`.
2. It gives the probability of a *reported* outbreak in the next 2 weeks
   per district-disease (gradient boosting on lagged reports; pooled
   PR-AUC 0.048, precision@20 0.087 — honest and low, see
   `docs/FORECAST-RESULTS.md`). Prophet/XGBoost case-count regression
   was dropped: it loses to predicting zero.
3. It watches symptom clusters (for example, brain-fever / AES) that can
   flag a rare threat like Nipah before lab confirmation — flagged as
   "investigate", never "confirmed".
4. It shows beds ONLY from hospital-reported free beds with a timestamp
   (none reported yet). No assumed hospitalisation rate is presented
   as fact.
5. Clinic staff file daily counts from a phone (also offline); the
   system raises Watch / Warning / Urgent alerts with SMS + email in
   test mode until real accounts are approved (see
   `docs/NEEDS_FROM_ME.md`).

Nipah is the priority track, but it is **not** forecast — Nipah has only
113 cases in 25 years, far too few to train a forecaster. Nipah is handled
by event-based early warning (AES clusters + risk map + contact tracing),
while forecasting runs on the high-frequency diseases (dengue, diarrhoeal
disease, cholera, malaria, chikungunya).

## Product build (Dec 2026) — start with one command (no Docker needed)

Native is the default — Docker is optional. On your laptop:

```powershell
.\setup_native.ps1    # Windows: checks tools, creates .env + database,
                      # migrates, loads 8,984 rows, installs everything
.\start_native.ps1    # backend http://127.0.0.1:8000, dashboard :5173
```

```bash
./setup_native.sh     # Linux / macOS — same thing
./start_native.sh
```

This starts local PostgreSQL 16 (no containers), applies migrations
(`db/migrations/`, 001–006 and 008), and loads the data
(8,984 rows / 796,427 cases). TimescaleDB is NOT required — plain
Postgres works. The only thing you fill in by hand is `.env`:
`cp .env.example .env`, then the SMS/email lines when you are ready
for real alerts (until then everything stays in test mode — logged,
sent to nobody). Run `python3 scripts/check_env.py` any time to see
what is set, missing, or still in test mode; it never prints a secret.
Full guide: `docs/DEPLOYMENT.md` (including how to install
PostgreSQL 16 on Windows and Linux). One-page user guide:
`docs/USER-GUIDE.md`. What works, what is test-mode only, and what
is unverified: `docs/PROGRESS.md`. End-to-end test (field report →
alert → SMS/email in test mode → acknowledge → close):
`scripts/e2e_test.py` — 25/25 passed on 25 Dec 2026 against live
Postgres 16 in the sandbox, native (no Docker). Docker one-command
setup and the TimescaleDB hypertable are NOT yet verified live — the
native path is the verified one; run `.\setup_native.ps1` on your
laptop and confirm the 8,984-row summary.

## Tech stack (proposed — not yet confirmed)

| Part | Choice | Why, in one line |
|---|---|---|
| Web dashboard | React + TypeScript, Tailwind, MapLibre | Map-first command screen, district side panel |
| Mobile reporting | Installable mobile web form | Clinic counts in under 30 s, offline queue |
| Backend | FastAPI (Python) | Forecasts, clinic reports, alerts, SSE live feed |
| Forecasting | Gradient boosting (outbreak probability) | Lagged reports only; baselines first, honest metrics |
| Database | PostgreSQL 16 + TimescaleDB | Weekly case data over many years stays fast to search |
| Alerts | MSG91 first (Twilio optional), SMTP email | Test mode by default; DLT template-exact |
| Tools | Docker, Git, VS Code | Same setup on every laptop |

## Folder map

```
iomp-project/
├── README.md                  <- you are here
├── PROJECT-STRUCTURE.md       <- map of every file, and its status
├── requirements.txt           <- Python packages, with versions
├── .gitignore                 <- what Git must not track (data, passwords, ...)
├── data/                      <- the datasets (see Data sources below)
├── proofs/                    <- PDFs and charts shown as proof
├── docs/
│   ├── RESULTS.md             <- Day 1 + Day 2 results, honestly
│   └── ARCHITECTURE.md        <- how the parts fit together
└── build/
    ├── DAY-1-PLAN.md
    ├── notebooks/             <- Day 1 Prophet, Day 2 XGBoost (done)
    ├── database/              <- Day 3 PostgreSQL + TimescaleDB (done)
    ├── backend/               <- Day 4 FastAPI (done)
    ├── frontend/              <- Day 5 React dashboard (done)
    └── nipah/                 <- Day 6 Nipah AES track (done)
```

## Data sources

| Data | Source | File |
|---|---|---|
| EpiClim — weekly district-wise epidemics, India, 2009–2022 (IDSP data) | Zenodo record 14580510, https://doi.org/10.5281/zenodo.14580510 — Kaur et al., arXiv:2501.18602 | `data/epiclim_clean.csv` (8,984 rows, 796,427 cases, 791 districts, 36 states/UTs, 10 diseases) |
| EpiClim, original download | Same Zenodo record, v1, 31 Dec 2024 | `data/epiclim_final_data.csv` (8,985 rows) |
| Nipah outbreak history, India 2001–2026 | Rajya Sabha Unstarred Q. No. 439 (3 Feb 2026) + WHO Disease Outbreak News 2026-DON634 (19 Dec 2026) | `data/nipah_outbreaks_india.csv` (11 outbreaks, 113 cases, 78 deaths) |
| HMIS hospital service data, All-India 2010–11 | AIKosh (IndiaAI) / data.gov.in, Ministry of Health and Family Welfare | `hmis-item-rpt-ind-for-2010-11.csv` (16,724 rows, state level) |

Checksums (MD5), so anyone can prove the files are the real ones:

| File | MD5 |
|---|---|
| `epiclim_final_data.csv` (original download) | `a6c961b95a454226e4720ae1745f9f16` — matches Zenodo's published MD5 exactly |
| `epiclim_clean.csv` (cleaned file we use) | `0e89a886ad162a9a136ad761259dbbe4` |
| `nipah_outbreaks_india.csv` | `c068d7b9877f350037247fab6538eb20` |

The data files are **not** in Git (see `.gitignore`). Download the EpiClim
file from the Zenodo link above and clean it as described in
`data/README.md`, or copy `epiclim_clean.csv` from the project folder.

## How to run it

### Day 1 + Day 2 — the models, in Google Colab

1. Upload `data/epiclim_clean.csv` to Colab (Files panel, upload icon).
2. Upload the Colab notebook — `build/notebooks/day1_prophet_dengue_maharashtra_colab.ipynb`
   (Day 2: `day2_xgboost_dengue_maharashtra_colab.ipynb`). These copies already
   read just `epiclim_clean.csv`, so no editing is needed.
3. Runtime > Run all.
4. Expected numbers — see the Results table below. If Step 1 says 713 rows
   instead of 378, you loaded the wrong file (`Final_data.csv`, not
   `epiclim_clean.csv`).

### Day 3 — the database, on your laptop (VS Code + Docker)

Full steps are in `build/database/README.md`. Short version:

```bash
cd build/database
docker compose up -d
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < schema.sql
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < seed_forecasts.sql
pip install pandas psycopg2-binary
python load_data.py
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < test_queries.sql
```

Expected after loading: `cases_weekly` 8,984 rows, `hospitals` 133,464 rows,
`model_runs` 4 rows. The 4 test queries and their expected results are in
`docs/RESULTS.md`.

## Results so far

Maharashtra dengue, weekly. Train on 2009–2021, test on 2022 (20 weeks —
the data ends 2022-05-16). A full-year 2021 check is also run every time,
because 2022 is thin.

| Model | 2021 MAE | 2021 RMSE | 2022 MAE | 2022 RMSE |
|---|---|---|---|---|
| **Prophet (Day 1)** | **14.1** | **20.4** | **5.9** | **8.6** |
| XGBoost (Day 2) | 14.6 | 21.4 | 17.4 | 22.5 |

MAE = average error, cases per week. Lower is better.
**Verdict: Prophet is the main forecaster; XGBoost is a second opinion.**
On 2021 they are almost tied (Prophet better by 0.5). On 2022 XGBoost is
clearly worse — it guessed 22–55 cases in quiet weeks when the real number
was 0. Full detail, test setup and the database checks: `docs/RESULTS.md`.
Day 7 (24 Dec 2026) re-checked the whole chain end to end — see
`docs/FINAL-TEST.md`. The backend forecast was re-run live and gave
-10.6, -8.0, -2.1, 0.2 again, exactly as Day 1.

## Honest limits — say these openly if asked

1. **2022 is a thin test.** Only 3 weeks in 2022 had reported cases (53 total).
   Judge the models on 2021, the full 52-week test.
2. **The HMIS file has no bed counts and no districts.** It is state-level
   service volumes only (2010–11). "Beds needed" is estimated from forecast
   cases, never measured. A real bed-count source is still missing.
3. **Prophet predicts negative cases in quiet weeks** (down to −10.6).
   The model does not clip at zero.
4. **XGBoost has no season curve.** It only sees last week's cases, rain,
   temperature and the month — that is why it over-guesses in quiet weeks.
   It never predicts negative cases, which is its one plus.
5. **2020 is thin.** Only 151 rows are from 2020 (COVID disrupted routine reporting).
6. **Deaths are missing in 71.6% of rows** — the models predict cases, not deaths.
7. **EpiClim has duplicate reports.** 1,096 rows sit in 496 groups that share
   the same (date, state, district, disease) — separate outbreak reports in
   the same week. The database uses its own `id` number instead of a unique key.

## What is done — Days 4 to 7 (all finished 24 Dec 2026)

- **Day 4 — FastAPI backend** (`build/backend/`): 7 APIs (health, forecast, trend, beds, alerts, alert check, models); Maharashtra dengue forecast re-verified live on Day 7 (-10.6, -8.0, -2.1, 0.2).
- **Day 5 — React dashboard** (`build/frontend/`): one page, trend graph + forecast table + district table + beds + alerts + models + Nipah box; `npm run build` passes.
- **Day 6 — Nipah AES early-warning track** (`build/nipah/`): cluster rule flags 44 AES clusters in 17 districts; Telangana history (7 cases, 5 deaths, last case 12 Dec 2026) listed separately.
- **Day 7 — Final end-to-end test** (`docs/FINAL-TEST.md`): whole chain run once in order, every number re-checked; 1 real bug found (see below).
- **Real-world hardening pass (24 Dec 2026)** — full-stack `build/docker-compose.yml` starts DB + backend + dashboard with one command (`docker compose up --build`); Dockerfiles in `build/`; health-authority user guide in `docs/HEALTH-AUTHORITY-GUIDE.md`; backend `POST /ingest` (validated weekly CSV ingest, verified live with a synthetic TEST week); SHAP reasons on XGBoost alerts (shap 0.54.1, verified live); honest district-bed apportionment in the beds endpoint (state total × facility share, labelled NOT measured). The compose file was YAML-checked only — Docker is not available in the sandbox, so it has **never been run live**. Details and the still-missing list: `docs/FINAL-TEST.md`, section "Real-world hardening pass — 24 Dec 2026".
- **Limits integration (25 Dec 2026)** — all six limits from the review
  wired into the working app and verified end to end (see
  `docs/FINAL-TEST.md`, section "Limits integration"): live-data status
  (`GET /data-status`, IHIP-export workflow in `docs/LIVE-DATA.md` — no
  public live feed exists); lab results (`GET/POST /lab-results`,
  `docs/LAB-LINK.md`, Telangana Nipah case study flagged CASE STUDY);
  SMS delivery status in mock mode + email `not_configured`; login and
  roles (demo logins in the UI as DEMO, write endpoints 403 for viewer);
  district choropleth map (Maharashtra 34/34 shapes matched); pooled
  XGBoost thin-state forecasts with the uncertainty label
  (Telangana 2.8 [0–78.6], UP 26.3 [0–369.2]; Delhi/Gujarat refused
  under 20 reports). `npm run build` exit 0; screenshots 24–33 in
  `docs/screenshots/`.

## What is still missing — say these openly if asked

1. **Full-stack compose not run live** — `build/docker-compose.yml` exists and its YAML is valid, but no Docker is available in the sandbox, so `docker compose up --build` has never been run. First live run (including the first-start schema/seed scripts and the one-time `load_data.py` load) is still untested. Live Postgres itself is also still untested — the database was checked in SQLite only.
2. **Live browser render — now tested (25 Dec 2026).** Screenshots
   24–33 in `docs/screenshots/` were taken in headless Chrome 159;
   every shot was looked at. One caveat: OpenStreetMap base tiles did
   not load in the sandbox (no tile network there), so the map's
   background is grey there — the district shapes and colours render.
3. **`/beds?state=India` — fixed after the Day 7 test.** It used to return 404; it now returns the India bed total (8,18,661) with no forecast, and a plain note saying forecasts are per state. Verified live after the fix.
4. **No live next-week forecast** — the forecast is still the Jan 2022 test weeks, not "next week from today"; the data ends May 2022.
5. **District map — now built (25 Dec 2026).** Leaflet choropleth in the
   Districts section (Maharashtra 34/34 shapes matched, 3 grey). Shapes
   are Census-2011-era; other states' name-matching is unverified
   beyond Maharashtra; OSM tiles need internet.
6. **SHAP — now present on the XGBoost alert path** (shap 0.54.1, verified live on the TEST week and a real 2022 week; see `build/backend/SHAP-NOTES.md`). XGBoost is unreliable on edge weeks, so Prophet stays the main forecaster.
7. **No Git repo yet** — `.gitignore` is written, but the folder is not in Git / GitHub.
8. **No Flutter app yet** — listed in the stack, not built.
9. **No live bed availability** — no "beds free now" source exists; the dashboard shows beds needed (forecast × 10%, assumed) vs TOTAL beds only.
10. **IDSP feed is automatic now, but partial** — `scripts/idsp_auto_fetch.py`
    downloads NCDC weekly outbreak PDFs via Wayback snapshots (the NCDC
    site returns 403 to automated requests) and imports the event rows;
    **210 of 237 weeks imported (8,399 ok rows), newest event week
    2026-W38**. It is *events only*, not a case series: the forecast
    still ends June 2022 and still needs a real IHIP export (IHIP is
    login-only), and 10 weeks have no Wayback snapshot while 3 more
    have no known URL yet. `GET /data-status` reports this live; full
    counts in `docs/IDSP-BACKFILL.md`.
11. **SHAP / alert reasons — now present** (see item 6 above).
12. **District beds as measured data** — district beds exist only as an honest apportioned estimate (state total × facility share, labelled NOT measured). The datasets in `docs/BED-SOURCES.md` have not been downloaded.
13. **SMS is mock-only; email alerts not wired** — alerts now carry a
    per-channel delivery status (dashboard / email / SMS). SMS in mock
    mode only records to `sms_outbox.json`; real sending needs a Twilio
    account and real recipient numbers, and email needs a Gmail send
    to be built (still `not_configured`, nothing is sent).
14. **Login / roles — now built (25 Dec 2026), demo-grade.** JWT login
    with admin / state / district / hospital / viewer roles; write
    endpoints refuse viewer (403) and anonymous users (401). But the
    user store is a JSON file of hashes (stand-in for a Postgres users
    table), the demo passwords are DEMO ONLY, the JWT secret must be
    set by hand (no default), and there is no password reset or audit
    log. Do not deploy with the demo accounts.
15. **Thin-state forecasts are weak by measurement** — the pooled model
    is wired in (`GET /forecast/thin`) with its label and wide
    intervals, but Uttar Pradesh backtest MAE 160.8 / RMSE 851.0 (the
    5,768-case week was missed), Telangana/Bihar MAEs are flattery
    (mostly-zero weeks), Bihar's forecast is stale (data ends 2019),
    and only dengue was tested.
