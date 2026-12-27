# Final end-to-end test — Day 7

**Date of test:** Thursday 24 December 2026
**Tested by:** Muse, in this sandbox (Linux, no Docker, no Postgres, no live browser)
**Rule followed:** every number below was re-checked today. Nothing is copied from a builder's claim without a re-run.

## What "end to end" means here

Data → models → database → backend → dashboard → Nipah track.
Each step was run once, in order, and the real result is written down — pass or fail.

---

## Step 1 — Data (a)

| Check | Expected | Seen today | Result |
|---|---|---|---|
| `data/epiclim_clean.csv` rows | 8,984 | 8,984 rows (8,985 lines with the header) | **PASS** |
| Total cases | 796,427 | 796,427 | **PASS** |
| Districts / diseases | 791 / 10 | 791 districts, 10 diseases | **PASS** |
| Maharashtra dengue rows / cases | 378 / 10,548 | 378 rows, 10,548 cases | **PASS** |
| Day 1 notebook unchanged (md5) | `31f8610d6eee3ef27da3dc467c720233` | `31f8610d6eee3ef27da3dc467c720233` — exact match | **PASS** |
| `epiclim_clean.csv` unchanged (md5) | `0e89a886ad162a9a136ad761259dbbe4` | `0e89a886ad162a9a136ad761259dbbe4` — exact match | **PASS** |
| Both notebooks still exist | day1 + day2, plus Colab copies | All 6 notebook files present, none edited | **PASS** |

## Step 2 — Models (b)

Re-read the saved outputs of the two executed notebooks (`day1_..._executed.ipynb`, `day2_..._executed.ipynb`). The notebooks were **not** re-run today (they were already run and verified in Colab on 23 Dec 2026); their stored outputs were checked.

| Model | 2021 MAE | 2021 RMSE | 2022 MAE | 2022 RMSE | Result |
|---|---|---|---|---|---|
| Prophet (Day 1) | 14.1 | 20.4 | 5.9 | 8.6 | **PASS** — matches the numbers in `docs/RESULTS.md` |
| XGBoost (Day 2) | 14.6 | 21.4 | 17.4 | 22.5 | **PASS** — matches the numbers in `docs/RESULTS.md` |

Verdict still stands: **Prophet is the main forecaster, XGBoost is a second opinion.**
Day 1 notebook also shows the 2022 forecast week by week: -10.6, -8.0, -2.1, 0.2 (see Step 4 — the live backend gave the same numbers today).

## Step 3 — Database (c)

| Check | Expected | Seen today | Result |
|---|---|---|---|
| `load_data.py --dry-run` | Runs, prints counts, loads nothing | Exit 0. "cases file: 8,984 rows ready to load, of which Maharashtra dengue: 378 rows, 10,548 cases. hospitals file: 133,464 rows ready to load" | **PASS** |
| Q1 — Maharashtra dengue | 378 rows, 10,548 cases | 378 rows, 10,548 cases | **PASS** |
| Q2 — last 52 weeks | 23 weekly rows, 459 cases | 23 rows, 459 cases | **PASS** |
| Q3 — model runs | 4 rows | 4 rows (Prophet 2021 14.1/20.4, Prophet 2022 5.9/8.6, XGBoost 2021 14.6/21.4, XGBoost 2022 17.4/22.5) | **PASS** |
| Q4 — 2021 filled weeks | 52 rows, 465 cases | 52 rows, 465 cases | **PASS** |

How Q1–Q4 were checked today: the 4 test queries were re-run against the CSVs loaded into SQLite (the sandbox has no Postgres). Q2 in SQLite used `-364 days` instead of Postgres `INTERVAL '52 weeks'` — same 52 weeks. The numbers are the same either way.
**Live Postgres / Docker: NOT TESTED.** There is no `psql` and no Docker in this sandbox. `schema.sql`, `seed_forecasts.sql` and the Postgres parts of `load_data.py` are still untested live. Test them on the laptop with `docker compose up -d` (see "Run the whole system" below).

## Step 4 — Backend (d)

Server started today in CSV-fallback mode with `uvicorn main:app --port 8000`. Prophet **was** installed here (version 1.6.0), so `/forecast` was tested live, not skipped. Every call below was made with `curl` today.

| API | What was seen | Result |
|---|---|---|
| `GET /` | `{"status": "ok", "database_mode": "csv-fallback", "prophet_installed": true}` | **PASS** |
| `GET /forecast?state=Maharashtra&disease=Dengue` | 4 weeks: 2022-01-03 **-10.6**, 2022-01-10 **-8.0**, 2022-01-17 **-2.1**, 2022-01-24 **0.2**. Trained on 2009-09-14 to 2021-12-27 (642 weeks). Backtest scores in the reply match Step 2. | **PASS** — matches Day 1 exactly |
| `GET /trend?state=Maharashtra&disease=Dengue&weeks=662` | 662 weeks, 10,548 cases. First week 2009-09-14: 96 cases. Last week 2022-05-16: 33 cases. | **PASS** |
| `GET /beds?state=Maharashtra` | Total beds **62,289**, forecast cases next 4 weeks 0.2, beds needed **0.0**, beds free after need 62,288. Source: Health Dynamics of India 2022-23 (MoHFW), 31.03.2023. 10% hospitalisation is labelled an assumption. | **PASS** |
| `GET /beds?state=Telangana` | Total beds **21,612**, beds needed **0.0** | **PASS** |
| `GET /beds?state=India` | **404 — "No data for Dengue in India."** The India total (8,18,661) is in the code (`BED_TOTALS`), but the endpoint tries to forecast Dengue for a state called "India" first, and there is no such state in the data, so it fails before returning the bed total. | **FAIL** — real bug, found today. Fix: return the bed total without a forecast for "India", or drop India from the bed list. |
| `GET /models` | 4 rows, exact scores from Step 2 | **PASS** |
| `GET /alerts` | `[]` — empty, no alert invented | **PASS** |
| `POST /alerts/check?state=Maharashtra&disease=Dengue` | `alert_raised: false`. Rule: biggest forecast week (0.2) vs threshold 21.0 (2x the last-4-week average of 10.5). No alert row written, so no `alerts.json` file was created. | **PASS** |

Small note: the forecast's lower/upper range wobbles a little between runs (for example -63.0 vs -60.6 on the first week). The main number (`predicted_cases`) does not wobble — it was -10.6, -8.0, -2.1, 0.2 again today. That wobble is expected; the backend README already says so.
Postgres mode of the backend: **NOT TESTED** (no Postgres here; `DATABASE_URL` was never set).

## Step 5 — Frontend (e)

| Check | Seen today | Result |
|---|---|---|
| `npm run build` (no `npm install` needed — `node_modules` already present) | Exit 0. `tsc` + `vite build` finished in 3.53 s. Output: `dist/index.html` + `dist/assets/index-CG9djEf5.js` (559 kB) + `dist/assets/index-oocLpLYK.css`. One warning only: the JS bundle is over 500 kB (Recharts is big) — harmless. | **PASS** |
| Built output exists | `dist/index.html` and `dist/assets/` present after the build | **PASS** |
| Live browser render | **NOT TESTED.** No live browser in this sandbox. The page was never seen on screen today. | **NOT TESTED** |

## Step 6 — Nipah track (f)

`python nipah_aes_detection.py` re-run today: **exit 0**.

| Check | Expected | Seen today | Result |
|---|---|---|---|
| AES rows / date range | 111 / 2009-12-07 to 2022-01-31 | 111 rows, 2009-12-07 to 2022-01-31 | **PASS** |
| AES districts / states | 52 / 12 | 52 districts, 12 states | **PASS** |
| AES cases / deaths | 3,848 / 1,090 | 3,848 cases, 1,090 deaths | **PASS** |
| District-weeks checked / weeks with cases | 4,858 / 110 | 4,858 / 110 | **PASS** |
| Flagged clusters | 44, across 17 districts | **44 clusters, 17 districts** | **PASS** |
| Biggest cluster | Muzaffarpur, Bihar, week of 2012-06-11, 341 cases vs baseline 19.1 | Muzaffarpur, Bihar, 2012-06-11, **341 cases, baseline 19.1** | **PASS** |
| Nipah history | 11 outbreaks, 113 cases, 78 deaths, CFR 69.0% | 11 outbreaks, 113 cases, 78 deaths, CFR 69.0% | **PASS** |
| Latest outbreak | Telangana, 7 cases, 5 deaths, last case 12 Dec 2026 | Telangana, 7 cases, 5 deaths, "last case 12 Dec 2026", "No new case since 12 Dec 2026 (as of 24 Dec 2026)" | **PASS** |
| Telangana AES rows in EpiClim | 0 | **0 rows** — checked directly in the CSV today | **PASS (and it is a limit)** — this data could never have caught the Dec 2026 Telangana outbreak. Data ends Jan 2022. |

## Step 7 — Chain check (g)

Do the dashboard's calls match the backend's routes? Read `build/frontend/src/api.ts`, `build/backend/main.py` and `build/frontend/vite.config.ts` today.

| Check | Result |
|---|---|
| Dashboard calls `/`, `/trend`, `/forecast`, `/beds`, `/alerts`, `POST /alerts/check`, `/models` — all 7 exist in `main.py` with the same names | **PASS** |
| Dashboard sends `weeks` to `/forecast` — backend accepts `weeks` (1–20) | **PASS** |
| Dashboard sends `state`/`disease` filters to `/alerts` — backend accepts them | **PASS** |
| Dashboard sends `district` to `/trend` and `/forecast` — backend accepts `district` | **PASS** |
| Vite proxy: `/api` → `http://127.0.0.1:8000`, dev/preview port 5173 | **PASS** |
| Frontend README run steps vs backend README: backend `uvicorn main:app --reload` on port 8000, frontend `npm install` + `npm run dev`, open `http://localhost:5173` — same in both READMEs | **PASS** |
| District names in `api.ts` are a fixed list (no `/districts` endpoint in the backend) | **PASS** — matches the Day 5 design; numbers are still fetched live per district |

---

## The whole chain, in one table

| Step | Part | Result today |
|---|---|---|
| 1 | Data — `epiclim_clean.csv` | **PASS** — 8,984 rows, 796,427 cases; MH dengue 378 / 10,548; notebook md5 unchanged |
| 2 | Models — Prophet + XGBoost | **PASS** — Prophet 2021 MAE 14.1, 2022 MAE 5.9; XGBoost 2021 MAE 14.6, 2022 MAE 17.4 |
| 3 | Database — load + 4 test queries | **PASS** in SQLite (Q1 378/10,548; Q2 23/459; Q3 4 rows; Q4 52/465). **Live Postgres NOT TESTED** |
| 4 | Backend — FastAPI, CSV-fallback | **PASS** — 8 of 9 calls OK, `/forecast` re-verified live (-10.6, -8.0, -2.1, 0.2). **1 FAIL: `/beds?state=India` returns 404** |
| 5 | Dashboard — React build | **PASS** — `npm run build` exit 0, `dist/` built. **Browser render NOT TESTED** |
| 6 | Nipah — AES cluster detection | **PASS** — exit 0, 44 clusters in 17 districts; Telangana has 0 AES rows (real limit) |
| 7 | Chain — dashboard ↔ backend | **PASS** — all 7 API calls match; ports and run steps agree (5173 ↔ 8000) |

**Overall: the chain works end to end in CSV-fallback mode. 1 real bug found (`/beds?state=India`), 2 things not tested live (Postgres, browser render).**

---

## Still not working / not tested live

1. **Live Postgres / Docker** — not tested. No Postgres or Docker in this sandbox. Run Day 3 on the laptop first.
2. **Live browser render of the dashboard** — not tested. `npm run build` passes, but nobody has seen the page on screen in this test.
3. **`/beds?state=India` returns 404** — the India bed total (8,18,661) is in the code but the endpoint fails before returning it. Maharashtra and Telangana work.
4. **Live next-week forecast** — the forecast is still the Jan 2022 test weeks (trained to end of 2021), not "next week from today". Data ends May 2022.
5. **District map** — the district view is a table (Maharashtra only), not a Leaflet map. No district shapes in the project.
6. **SHAP** — listed in the stack, not built. No alert is explained yet.
7. **Git repo** — `.gitignore` exists, but the folder is not in Git / GitHub yet.
8. **Flutter app** — listed in the stack, not built.
9. **Live bed availability** — no "beds free now" source exists. The dashboard shows beds needed (forecast × 10%, assumed) vs TOTAL beds only. HMIS 2010-11 has no bed counts and no districts.
10. **Postgres mode of the backend** — written but never run live (`DATABASE_URL` never set).
11. **Alert write path through a real alert** — no real alert has ever fired (January forecasts are too low). The write path was tested with a test row on Day 4 and deleted; it was not re-tested today.
12. **Nipah live detection** — AES data ends Jan 2022 and Telangana has zero AES rows, so this track cannot see the Dec 2026 outbreak. It is a backtest on old data, not live surveillance.

---

## Run the whole system (Windows laptop, VS Code)

**Terminal 0 — database (only once, or after changes):**

```bat
cd iomp-project\build\database
docker compose up -d
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < schema.sql
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < seed_forecasts.sql
pip install pandas psycopg2-binary
python load_data.py
docker exec -i epidemic_db psql -U epidemic -d epidemic_tracker < test_queries.sql
```

Expected: Q1 378 / 10,548; Q2 23 / 459; Q3 4 rows; Q4 52 / 465.
(If Docker is not running yet, skip this terminal — the backend below works without it, in CSV-fallback mode.)

**Terminal 1 — backend (leave running):**

```bat
cd iomp-project\build\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

First run takes a few extra minutes (Prophet builds CmdStan once). Docs at `http://127.0.0.1:8000/docs`. Check `http://127.0.0.1:8000/forecast?state=Maharashtra&disease=Dengue` shows -10.6, -8.0, -2.1, 0.2.
To use Postgres instead of the CSV file, set this in the same terminal before starting uvicorn (your own password): `set DATABASE_URL=<redacted>`

**Terminal 2 — dashboard (leave running, backend must be up first):**

```bat
cd iomp-project\build\frontend
npm install
npm run dev
```

Then open `http://localhost:5173` in the browser. If the backend is not running, the page says so and shows no numbers.

**Nipah check (any terminal, no server needed):**

```bat
cd iomp-project\build\nipah
python nipah_aes_detection.py
```

Expected: exit 0, "Flagged clusters: 44", "Districts with at least one flagged week: 17".

## Update after the test (24 Dec 2026, same day)

The one bug found above is fixed. `GET /beds?state=India` no longer
returns 404. The backend (`build/backend/main.py`) now returns the
India bed total (8,18,661) with no forecast and a plain note saying
forecasts are per state. Re-verified live with uvicorn in CSV-fallback
mode: `/beds?state=India` → 200, total_beds 818661, beds_needed null;
`/beds?state=Maharashtra` → 200, total_beds 62289, beds_needed 0.0;
`/forecast?state=Maharashtra&disease=Dengue` → -10.6, -8.0, -2.1, 0.2,
unchanged. The README's "still missing" list was updated to match.

---

## Real-world hardening pass — 24 Dec 2026

This section records the hardening work done after the Day 7 test
above. Nothing above this line was rewritten. What was added, what
was checked, and what is still not ready are listed separately, so
nothing here is claimed on trust.

### What this pass added

1. **Full-stack docker-compose** — `build/docker-compose.yml` (new).
   One command starts all three parts together: DB (TimescaleDB
   pg16, same image as Day 3) + backend (FastAPI, uvicorn) +
   frontend (React/Vite dev server) on ports 5432 / 8000 / 5173.
   DB healthcheck, `depends_on` with `service_healthy`, `pgdata`
   volume, env vars with `changeme` defaults. The DB container also
   runs the Day 3 `schema.sql` + `seed_forecasts.sql` automatically
   on first start (mounted read-only into
   `/docker-entrypoint-initdb.d/`), so the 5 tables and the 4 model
   scores exist without a manual step. The case data itself is
   **not** loaded automatically — `load_data.py` is still a one-time
   manual step (see the compose file header). The database-only
   compose (`build/database/docker-compose.yml`) was **not** touched.
2. **Dockerfiles for the stack** — `build/Dockerfile.backend` and
   `build/Dockerfile.frontend` (new), plus `build/.env.example` and
   a repo-root `.dockerignore`. Both Dockerfiles build from the repo
   root so that `build/backend/` stays untouched (another agent owns
   it). The backend image installs `build-essential` because
   Prophet builds CmdStan on the first forecast and that needs a C++
   compiler. The data CSV is mounted read-only at `/app/data`,
   not copied into the image, so there is one true copy of the data.
3. **Frontend runs on `npm run dev`, not build+serve** — chosen
   because the backend has no CORS, so the dashboard only reaches it
   through the Vite `/api` proxy. One small fix was needed for Docker
   and was made in `build/frontend/vite.config.ts`: the proxy target
   now reads `VITE_API_PROXY_TARGET` (default
   `http://127.0.0.1:8000`, so local dev is unchanged); the compose
   file sets it to `http://backend:8000`. Without this, the proxy
   inside the container would point at the frontend container itself.
4. **Health-authority user guide** — `docs/HEALTH-AUTHORITY-GUIDE.md`
   (new), in plain simple words: who uses it (district surveillance
   officer, state officer, hospital admin), what each one sees and
   does, the Monday weekly routine, step-by-step what to do when an
   alert fires (including verifying with the district first, and
   that alerts are dashboard/API only — no SMS yet, so a person must
   pass them on), what to do when the Nipah track flags a cluster
   (same-day escalation, lab confirmation, contact tracing,
   isolation), and the honest limits (data ends May 2022, beds are
   totals not live availability, Nipah is event-based not forecast,
   no SMS, no login).

### What was verified in this pass

| Check | Result |
|---|---|
| `build/docker-compose.yml` YAML syntax (PyYAML parse) | **PASS** — 3 services (db, backend, frontend), ports 5432/8000/5173, healthchecks on db + backend, `depends_on` healthy conditions |
| Every file the compose file references exists (Dockerfiles, `.env.example`, `database/schema.sql`, `database/seed_forecasts.sql`, `data/epiclim_clean.csv`) | **PASS** |
| Backend endpoints/ports referenced are real — read `build/backend/main.py` and `build/backend/README.md` today | **PASS** — 7 endpoints (`/`, `/forecast`, `/trend`, `/beds`, `/alerts`, `POST /alerts/check`, `/models`), port 8000, `DATABASE_URL` for Postgres, CSV-fallback default |
| `vite.config.ts` change typechecks (`npx tsc --noEmit`) and `npm run build` still passes | **PASS** — `tsc` exit 0, `vite build` finished in 4.52 s (same >500 kB Recharts warning as Day 7) |
| `docker compose up` run live | **NOT TESTED** — there is no Docker in this sandbox (`docker: command not found`). The compose file was syntax-checked only. First live run is on the laptop. |
| Postgres mode of the backend through the compose stack | **NOT TESTED** — same reason as above. Still untested live, as in the Day 7 list. |

### Update — backend items landed and verified live (24 Dec 2026, later the same evening)

The three items above were not present when the docs pass checked,
but the parallel backend pass has since landed and verified them
live in CSV-fallback mode (uvicorn + curl). This update corrects
the record; the earlier note is kept above so the order is honest.

- **POST /ingest — PRESENT and verified.** `build/backend/ingest.py`,
  `POST /ingest` in `main.py`. Validates columns, Monday dates,
  cases ≥ 0, no future dates (400s verified for a missing `Temp`
  column, a Tuesday date, a 2027 date, and negative cases).
  TEST file `build/backend/test_ingest_high_week.csv` (synthetic,
  ONE week, Monday 2022-05-23, Maharashtra dengue, 120 cases across
  8 districts, labelled TEST everywhere) → 200, rows_added 8,
  rows_rejected [], new latest date 2022-06-13 (Maharashtra dengue
  latest 2022-05-23). CSV mode appends to
  `data/epiclim_ingested.csv` (8 TEST rows only) and never touches
  `epiclim_clean.csv` (md5 unchanged). `/trend` after ingest:
  2022-05-23 = 120 cases, total 10,668, 663 weeks. Reset: delete
  `epiclim_ingested.csv` + `build/backend/alerts.json`, restart.
  Postgres mode INSERT is written but NOT tested live.
- **SHAP / alert reasons — PRESENT and verified.** `shap` 0.54.1
  installed; `build/backend/xgboost_alert.py`,
  `GET /alerts/xgboost-check`, reasons on saved alerts
  (`build/backend/SHAP-NOTES.md`). TEST week 2022-05-23: observed
  surge 120 vs threshold 21.0 → alert id 1 saved; XGBoost predicted
  12.1 vs actual 120 (under-predicted). Top-3 SHAP drivers:
  temperature last week 312.1 K −8.95, cases last week 33 +6.96,
  rain last week 0.012 −5.21. Real week 2022-05-16: XGBoost
  predicted 103.2 vs actual 33 (over-predicted); top driver
  temperature 319.8 K +93.07. XGBoost is unreliable on edge weeks —
  kept as second opinion, Prophet stays main forecaster.
  Fallback to XGBoost feature-importance was also verified.
- **District beds — PRESENT as an honest estimate.**
  `build/backend/beds.py`, `GET /beds?state=…&district=…` with
  optional `district_facility_share`. Without a share it returns
  the state total only and says district beds are NOT measured.
  With a share (e.g. Pune 0.12) it returns 7,475 beds, labelled
  "Estimate, apportioned from state total… NOT measured".
  Example script: `beds_apportionment_example.py`. No district
  bed-count dataset was downloaded; the share must be supplied
  by the user/authority from real facility counts.

### STILL not real-world ready (after this pass, corrected)

1. **The compose stack has never been run.** YAML is valid, but no
   container has ever started from it. First `docker compose up
   --build` on the laptop is still an untested step — including the
   first-start schema/seed scripts and the manual `load_data.py` run.
2. **No live IDSP feed.** Data still ends May 2022, but new weekly
   reports can now be loaded through `POST /ingest` (validated;
   TEST file verified live). Until a health authority supplies
   weekly reports, the system cannot see anything after 16 May 2022
   except TEST data.
3. **No live bed availability.** Beds are totals from 31.03.2023,
   and "beds needed" is forecast × 10% (assumption). No hospital
   reports free beds live. District beds are now available only as
   an honest apportioned estimate (state total × facility share,
   labelled NOT measured).
4. **No SMS gateway.** Alerts are in-app/API only. A person must
   pass every alert on by phone or the state's own channel.
5. **No login / roles.** Anyone who opens the dashboard sees
   everything. No patient data is in the system, but there is also
   nothing stopping anyone from pressing "Check for alerts".
6. **SHAP / alert reasons — now present** (see update above).
   SHAP 0.54.1 runs on the XGBoost alert path; every alert carries
   a plain-language reason. XGBoost is unreliable on edge weeks,
   so Prophet stays the main forecaster.
7. **District beds as measured data, and no district map** —
   district beds exist only as an apportioned estimate (see above);
   the district view is still a table (Maharashtra only), not a map.
8. **Forecast is still the Jan 2022 test weeks**, not "next week
   from today" (same as Day 7 item 4).
9. **No Git repo, no Flutter app** (same as Day 7 items 7–8).
10. **No live browser render of the dashboard** (same as Day 7 item
    2). `npm run build` passes, but the page has still not been seen
    on screen.
11. **Alert write path — now fired, but only on TEST data.**
    `POST /alerts/check` after the TEST ingest raised alert id 1
    (observed surge 120 vs threshold 21.0) and saved it with a
    reason. No alert has ever fired on real data; January 2022
    forecasts are too low to cross the rule. Postgres-mode alert
    storage is untested live, and the Day 3 alerts table has no
    `reason` column, so in Postgres mode the reason lives only in
    the message text.
12. **Nipah live detection** — still a backtest on old data; AES data
    ends Jan 2022 and Telangana has zero AES rows (same as Day 7
    item 12).

### One-command startup (Windows laptop)

```bat
cd iomp-project\build
docker compose up --build
```

Then open `http://localhost:5173` (dashboard) and
`http://127.0.0.1:8000/docs` (backend docs). First time only, load
the data once (see the header of `build/docker-compose.yml`).
Stop with `docker compose stop`. Do not run this and
`build/database/docker-compose.yml` at the same time — both use port
5432 and the container name `epidemic_db`.

---

## 24 Dec 2026 — GitHub-inspired UI, outbreak TEST, email blocker, screenshots

### UI (GitHub references)
- shadcndashboard/shadcndashboard (MIT) — stat cards, card headers, breadcrumb page header, second chart beside trend chart.
- Sachin70082/airframe-react (MIT) — small uppercase group labels, thin borders, icon + label sidebar, plain light theme.
- Kartikharitwal/Emergency-Coordination-System (MIT) — capacity as share of total beds, alert counts as pills.
- No code copied, no dependency added. `npm run build` exit 0 (vite build 6.55 s).
- Files: build/frontend/src/components/icons.tsx (new), KpiCard.tsx (new), YearlyChart.tsx (new), App.tsx, BedsBox.tsx, index.css, README.md (repos table appended).

### Outbreak TEST (synthetic, NOT real)
- File: build/backend/test_outbreak_recent_week.csv — 12 rows, TEST_SYNTHETIC, week Monday 2026-12-14, Maharashtra dengue, 180 cases (Pune 42, Nagpur 33, Thane 27, Nashik 22, Aurangabad 18, Kolhapur 15, Satara 13, Ahmednagar 10) + 4 low baseline weeks (2026-11-16 to 12-07, 8/11/9/12 cases, Pune only — required for lag features).
- Ingest: 12 rows added, 0 rejected, new latest date 2026-12-14. Trend: before 10,548 cases / 662 weeks; after 10,768 / 901 weeks.
- Alert: POST /alerts/check FIRED — alert id 1, saved 2026-12-24T17:45:39Z. Observed-surge rule crossed: 180 vs threshold 20.0 (2x prior-4-week avg 10.0). Forecast rule did NOT cross (recent-4-week avg 53.0, threshold 106.0, biggest Prophet forecast -12.1).
- XGBoost: predicted -1.9 vs actual 180 (under-predicted ~182). SHAP top driver: cases last week 12, -11.74; then month December -8.86; rain last week 0.020, -4.5. Reason: "Cases jumped to 180 in the week of 2026-12-14, vs an average of 10.0 in the 4 weeks before (threshold 20.0). XGBoost predicted -1.9 cases for that week (actual 180). Strongest driver: cases last week was 12 cases, which pulled the prediction down by 11.74 cases."
- Consequence: TEST ingest shifted the Prophet forecast — /forecast now returns -19.5 / -16.6 / -12.5 / -12.1 for Jan 2026 weeks (trained to 2025-12-29), NOT the original -10.6 / -8.0 / -2.1 / 0.2. Reset before real use: delete data/epiclim_ingested.csv + build/backend/alerts.json, restart backend (see docs/OUTBREAK-TEST.md).
- Real data untouched: epiclim_clean.csv md5 0e89a886ad162a9a136ad761259dbbe4 before and after.

### Email alert: NOT SENT (blocked)
- Gmail: not connected. Muse Mail: this account has no Muse Mail inbox (mail.handoff failed, verified twice). Zero emails sent — do not claim otherwise.
- To finish: connect Gmail at https://agent.meta.ai/connectors/connect/gmail (or set up a Muse Mail inbox), then send ONE email to the user with subject starting "TEST ALERT —" and the numbers above, stating the data is synthetic test data, NOT real cases. Exact draft is in docs/OUTBREAK-TEST.md section 6.

### Screenshots (real, headless Chromium, 1440x900 unless noted)
All under docs/screenshots/:
- 01-overview-kpi.png (170,147 B) — KPI cards: total 10,768, weeks 901, Prophet MAE 14.1, beds 62,289, AES clusters 44.
- 02-forecast.png (160,197 B) — trend chart with 180-case spike at 2026-12-14 + forecast table.
- 03-districts.png (154,995 B) — districts table.
- 04-beds.png (238,601 B) — beds 62,289 total, 0 needed.
- 05-alerts.png (224,007 B) — fired TEST alert id 1 with full reason + XGBoost second opinion.
- 06-models.png (210,778 B) — Prophet 14.1/20.4, 5.9/8.6; XGBoost 14.6/21.4, 17.4/22.5; Prophet is main forecaster.
- 07-nipah.png (235,774 B) — Nipah: 44 clusters, 17 districts, ~69% CFR, Telangana Dec 2026 case study 7 cases/5 deaths.
- 08-api-docs.png (57,201 B, 780x499) — Swagger UI, GET /forecast executed live, Code 200, -19.5 / -16.6 / -12.5.
- 09-full-dashboard.png (879,580 B, 1440x5512) — full-page dashboard.
- No "before" alert screenshot exists (alert already fired) and no email screenshot exists (email was not sent). Neither was faked.

### Still not real
Synthetic test week only; no live IDSP feed; no live beds; email is a one-off test, not a production email/SMS service; no district map, no login, no Flutter app.

## 24 Dec 2026 — Rich dashboard: other states, heatmap, bed surge, test-data panel (real data)

The dashboard was NOT simplified. It stays a neat, professional
health-surveillance page with all 10 sections, plus the four new
pieces below. Screenshots 10–23 are new (01–09 untouched).

### What changed

- **Backend (new endpoints, no API broken):** `GET /states`
  (per-state totals for a disease), `GET /districts` (per-district
  totals for a state+disease), `GET /nipah/clusters` (the 44 flagged
  AES clusters, Day 6 rule run live). `database.py` gained
  `data_row_count`, `state_totals`, `district_totals`, `aes_clusters`;
  `models.py` gained `StateTotal`, `DistrictTotal`, `NipahCluster`.
- **Forecast honesty rule (backend):** a forecast needs at least 100
  raw weekly reports (`MIN_ROWS_TO_FORECAST`). Before this, the check
  only looked at the filled-series length: Telangana dengue (47 real
  reports, 568 filled weeks) got a forecast, and `/beds` turned it
  into "beds needed: 0.0"; Delhi (18 reports) got a forecast of −597
  cases for Jan 2019. Both are now HTTP 400 "Too little data to
  forecast". `/beds` for a thin state returns the real bed total with
  beds needed null and the honest reason.
- **Frontend (new files):** `HeatmapGrid.tsx` (district × week,
  top 10 districts × last 12 weeks), `NipahClustersTable.tsx`,
  `BedSurgeChart.tsx` (beds needed per forecast week + capacity bar +
  green/amber/red surge indicator), `OtherStatesTable.tsx`,
  `TestDataPanel.tsx` (file upload → `POST /ingest`, TEST-labelled).
  Rewrote `DistrictSection.tsx` to use `/districts` (all states, not
  just Maharashtra). `BedsBox.tsx` shows a plain note for states
  without a verified bed total. `App.tsx` gained the state list from
  `/states`, the Other States / Heatmap / Test Data sections, a TEST
  banner, the thin-data banner, and a wide-range warning.
  `src/index.css` gained heatmap, legend and "What does this mean?"
  styles. The old hardcoded district list is gone from `api.ts`.

### Real state totals — dengue (from `GET /states`, 24 Dec 2026)

Dengue total 238,353 cases / 1,634 rows; all diseases 796,427 cases /
8,984 rows / 791 districts / 36 states-UTs. Biggest states: Delhi
80,452 (18 rows, too thin); West Bengal 48,498 (150, forecast);
Arunachal Pradesh 17,085 (40, too thin); Puducherry 15,944 (24, too
thin); Maharashtra 10,548 (378, forecast); Uttar Pradesh 9,769 (57,
too thin); Bihar 9,501 (34, too thin); Tamil Nadu 7,224 (220,
forecast); Karnataka 5,894 (190, forecast); Chandigarh 5,710 (24, too
thin); Kerala 5,327 (168, forecast); Rajasthan 3,405 (26, too thin);
Assam 2,869 (37, too thin); Telangana 2,530 (47, too thin); Gujarat
804 (13, too thin); Andhra Pradesh 596 (15, too thin). Full 16-row
table in `build/frontend/README.md`.

### API numbers checked live (CSV-fallback, Prophet 1.6.0)

- `/trend`: Maharashtra 10,548 / 662 wks (last 2022-05-16: 33);
  Karnataka 5,894 / 641 (last 2022-06-13: 28); Tamil Nadu 7,224 /
  657 (last 2022-06-06: 19); West Bengal 48,498 / 608 (last
  2022-05-09: 272); Telangana 2,530 / 568.
- `/forecast` Jan 2022: Maharashtra −10.6/−8.0/−2.1/0.2; Karnataka
  −4.5/−1.4/−1.2/−4.1; Tamil Nadu 4.7/4.1/0.3/−4.2; Kerala
  −3.3/−2.8/−1.3/−0.6; West Bengal −123.7/−125.8/−116.3/−112.4,
  range −512 to +278 (flagged "very uncertain" in the UI).
  Telangana / Delhi / Gujarat / Uttar Pradesh: HTTP 400.
- `/beds`: Maharashtra 62,289 total, 0.2 forecast cases, 0.0 needed;
  Telangana 21,612 total, needed null; Karnataka/TN/WB: HTTP 404.
- `/districts`: Maharashtra 34 districts sum to 10,548 (Nagpur 879);
  Karnataka 39 districts sum to 5,894 (Raichur 1,070).
- `/nipah/clusters`: 44 clusters, 17 districts; newest Bhandara
  2019-10-07 (4 cases, baseline 0.0); oldest Muzaffarpur 2011-06-27
  (132 cases, baseline 129.0). Matches
  `build/nipah/nipah_aes_detection.py` output exactly.
- `POST /ingest` (4-row test file): 2 added, 2 rejected (row 3:
  Tuesday date; row 4: negative cases), new latest date 2022-06-13,
  total 10,548 → 10,560 while TEST rows loaded. Cleaned up after:
  `data/epiclim_ingested.csv` deleted, backend restarted, total
  verified back to 10,548, no `alerts.json` created (the "Check for
  alerts" button was never pressed).

### Build result

`npm install` clean; `npm run build` exit 0 (`tsc` + `vite build`,
3.75 s; same harmless >500 kB Recharts chunk warning).

### Screenshots (real, headless Chrome for Testing 159 via Playwright, 1280×1000)

All under `docs/screenshots/`; 10–20 real data only, 21 real
Telangana data, 22–23 the TEST upload (labelled TEST). The Meta
Chromium binary on this VM refuses to start without its WebGL domain
policy, and the Playwright CDN download kept failing, so Chrome for
Testing was fetched from storage.googleapis.com instead.

- 10-overview-rich.png (208,846 B); 11-other-states.png (208,835 B);
  12-forecast.png (211,534 B); 13-heatmap.png (194,664 B);
  14-districts.png (181,273 B); 15-beds-surge.png (278,606 B);
  15b-bed-surge-chart.png (181,687 B); 16-alerts.png (259,909 B);
  17-models.png (227,111 B); 18-nipah.png (235,625 B);
  19-test-data.png (275,433 B); 20-full-dashboard-rich.png
  (1,492,749 B, 1280×9500); 21-telangana-thin-data.png (200,662 B);
  22-test-data-result.png (203,641 B); 23-test-banner-overview.png
  (210,384 B).
- Every screenshot was looked at: the page is neat and professional,
  all sections render with real numbers, and the thin-data banner,
  heatmap colours, surge chart and TEST labelling all show as
  designed. Two bugs found while looking: bed-surge Y-axis ticks
  garbled (fixed with a 2-decimal formatter) and the test-result shot
  landing on the Overview because of a slow smooth scroll (fixed by
  waiting for the result text and using instant scrolling).

### Still not done

Bed totals for only 3 states; no backtest scores except Maharashtra
dengue; West Bengal forecast very uncertain; heatmap is the quiet
Feb–May 2022 window; no live data feed, no live beds, no district
map, no login, no Flutter app. Same as before, plus: the heatmap
only ever shows the last 12 weeks, and the TEST upload panel has no
server-side delete (removal is delete-the-file + restart).

---

## Limits integration — all six limits wired in (25 Dec 2026)

The four piece-workers' modules (live-data + lab, SMS + auth, district
map, thin-state forecast) were wired into the working app, verified end
to end in the sandbox, screenshotted in a real headless browser, and
re-zipped. Data file untouched: `data/epiclim_clean.csv` md5
`0e89a886ad162a9a136ad761259dbbe4` before and after. No 2023–2026 cases
invented; no real email or SMS sent; no real credentials committed.

### What was wired (backend, `build/backend/main.py`)

- Auth routes registered (`POST /auth/login`, `POST /auth/register`
  admin-only, `GET /auth/me`); users file pointed at a temp file for
  testing via `USERS_PATH` — **no `users.json` with demo passwords was
  left in the repo** (only `seed_demo_users.py` ships).
- Lab routes: `GET /lab-results` from `lab.py` kept public; the
  unprotected `POST /lab-results` it registers is removed and replaced
  with a protected one (`lab-results:write`). One deliberate change in
  `auth.py`: `state_officer` now also has `lab-results:write` (a state /
  district surveillance officer files lab results on a lab's behalf —
  see `docs/LAB-LINK.md`).
- `GET /forecast/thin?state=&disease=` — pooled XGBoost forecast with
  label, raw-report count, last observed week and 95% interval; HTTP
  400 naming the row count for < 20 reports.
- `GET /data-status` — data ends, last Maharashtra dengue week, live-feed
  status, lab-link status, SMS/email status.
- `POST /alerts/check` returns `delivery_status` (dashboard / email /
  SMS). SMS is sent **only in mock mode** (records to `sms_outbox.json`,
  no real SMS); email is always `not_configured` (nothing sent).
- Write endpoints protected: `/ingest`, `/alerts/check`, `/lab-results`
  (POST). GET endpoints stay public. `requirements.txt` (root and
  backend) now includes PyJWT 2.10.1, twilio 9.8.0, bcrypt 4.1.3
  (installed into the sandbox venv and verified).

### Frontend (`build/frontend/`)

- `DistrictMap` wired into the Districts section; the stale "a table,
  not a map" line in `DistrictSection.tsx` was fixed to say the map
  above shows the same totals as colours. `?state=` / `?disease=` URL
  parameters added (deep-link a state, e.g. `/?state=Telangana`).
- Login section (`LoginSection.tsx`): form → `POST /auth/login`, JWT in
  localStorage, sent as Bearer on all write calls; logged-in user +
  role shown; demo logins listed in the UI as DEMO.
- Lab section (`LabSection.tsx`): list from `GET /lab-results`, Telangana
  Nipah case study flagged CASE STUDY, submit form for admin / state
  officer only.
- Alerts section shows the delivery-status table (dashboard / email /
  SMS) after a check; Forecast section shows the thin-state forecast
  with label + row count + interval, or the refusal message.
- Prominent banner on every view: "Data ends 16 May 2022 — no live feed
  yet", with the IHIP-export workflow pointer (`docs/LIVE-DATA.md`).
  Heatmap, bed-surge chart, test-data field and state picker unchanged.

### Test numbers (all live, CSV-fallback mode, Prophet 1.6.0)

- Login: demo-admin + demo-viewer log in (admin token 224 chars);
  wrong password → 401; `/auth/me` without token → 401; `/auth/me`
  as admin → `demo-admin / admin / Maharashtra`.
- Lab: POST as viewer → 403; without token → 401; as state officer →
  201, record id 1 (Pune, Dengue, week 2026-12-21, 40 tested / 5
  positive, presumptive, ref TEST-INT-001); bad record
  (positives 99 > samples 40) → 400; GET → count 1. The test record
  was deleted afterwards; `lab_results.json` is back to empty
  (`{"version": 1, "records": []}`).
- Thin forecast: Telangana 47 reports, 2,530 cases, last week
  2022-03-07 → 2.8 [0–78.6] ×3, 3.5 [0–79.3]; Uttar Pradesh 57
  reports → 26.3 [0–369.2], 24.7 [0–367.5] ×3; Delhi → HTTP 400
  (18 raw reports); Gujarat → HTTP 400 (13). All identical to
  `docs/THIN-STATE-FORECAST.md`.
- Pooled backtest re-run standalone (same numbers as the worker):
  Telangana MAE 3.4 / RMSE 3.4; Uttar Pradesh MAE 160.8 / RMSE 851.0;
  Maharashtra control MAE 10.5 / RMSE 16.7; Bihar MAE 5.9 / RMSE 11.6.
- SMS mock: TEST ingest (12 rows, week 2026-12-14, 180 cases) as admin
  → 12 added, 0 rejected, total 10,548 → 10,768; `/alerts/check` as
  admin → alert id 1 raised, delivery SMS `sent` via mock, id
  `mock-0b4ef452a5f7` to +919876543210, email `not_configured`,
  `is_test: true`. No real SMS was sent. TEST artefacts
  (`data/epiclim_ingested.csv`, `alerts.json`) deleted after; totals
  verified back to real data only.
- Real-data alert found while screenshotting (no TEST rows): latest
  real week 2022-05-16, 33 cases vs threshold 4.5 (2× prior-4-week
  average 2.2) — observed-surge rule; XGBoost predicted 103.2 for
  that week. Mock SMS `mock-3cd689d89fa1` ("OUTBREAK ALERT", not TEST)
  and a second check's `mock-2e80be0e0f28` were recorded. The two
  checks wrote two identical alert rows — the known duplicate-row
  rough edge, still unfixed. `alerts.json` was deleted after testing.
- Protection re-test (the `require_permission` store bug the worker
  fixed): viewer → 403 on `/ingest`, `/alerts/check`, `/lab-results`
  (POST); no token → 401 on all three; admin passes all three.
- `/data-status`: `data_ends` 2022-06-13 (latest week anywhere in the
  file), `last_maharashtra_dengue_week` 2022-05-16, live feed
  `not_available`, lab results stored 0, SMS provider `mock`,
  email `not_configured`.
- `/districts?state=Maharashtra&disease=Dengue`: 34 districts, sum
  10,548 (Nagpur 879 top); with TEST rows loaded the sum was 10,768.
  `/states?disease=Dengue`: 34 states, 238,353 cases real (238,573
  with TEST rows).
- Nipah script re-run: 44 flagged AES clusters, biggest Muzaffarpur
  2011-06-27 (132 cases, baseline 129.0). Same as Day 6.

### Build results

- `npm run build`: exit 0, `tsc` + `vite build`, 687 modules, 4.75 s
  (final rebuild 6.65 s); same harmless >500 kB Recharts chunk warning;
  `dist/assets/index-*.js` 800.97 kB.
- Backend starts clean in CSV-fallback mode (`uvicorn main:app`,
  Prophet installed, health 200).

### Screenshots (real, Chrome for Testing 159 headless, 1280×1000)

All under `docs/screenshots/`; 24–33 are new, none overwrite 01–23.
Every shot was looked at.

- 24-overview-banner.png (229,720 B) — banner "Data ends 16 May 2022 —
  no live feed yet" + KPIs (10,548 / 662 weeks / MAE 14.1 / 62,289 beds
  / 44 clusters).
- 25-district-map-maharashtra.png (189,881 B) — Leaflet choropleth,
  "Shapes matched: 34 of 34", 3 shapes grey, legend, fixed table text.
  OpenStreetMap base tiles did NOT load in the sandbox (no tile
  network there) — the grey background is missing tiles, not missing
  data; shapes, colours and popups all render. Tiles should load on a
  laptop with internet.
- 26-login.png (241,179 B) — login form + 5 demo logins as DEMO.
- 27-lab-section.png (240,956 B) — CASE STUDY card + "Lab results on
  file (0)".
- 28-thin-forecast-telangana.png (189,763 B) — label + 2.8 [0–78.6].
- 29-thin-forecast-up.png (194,796 B) — 26.3 [0–369.2]; heatmap below
  shows the 5,754-case Firozabad week.
- 30-thin-forecast-delhi-refusal.png (215,527 B) — "No pooled forecast
  … only 18 raw reports".
- 31-login-logged-in.png (263,604 B) — "Logged in as demo-admin — admin".
- 32-alerts-delivery-status.png (212,452 B) — delivery table: Dashboard
  sent, Email not_configured, SMS "sent via mock … +919876543210 —
  mock-2e80be0e0f28"; topbar badge now reads "1 alert on file".
- 33-full-dashboard-integrated.png (1,990,434 B, 1280×12331) — whole
  page: banner, KPIs, trend, forecast, other states, heatmap, Nipah
  clusters, map, districts, beds, alerts, bed surge, lab (form visible
  while logged in), models, Nipah, test data, login, footer.

Two bugs found while looking and fixed: (1) the district table still
said "a table, not a map" after the map was wired (fixed in
`DistrictSection.tsx`, rebuilt, re-screenshotted 25 and 33); (2) the
delivery-status panel only exists in the page session where the check
ran, so the first 32 shot missed the SMS row after a reload (re-ran
the check in-session and re-shot). One pre-existing rough edge left
alone: the topbar "No surge alert" badge only refreshes on page load,
so it lags a check run in the same session.

### Zip

`build/iomp-full-build.zip` rebuilt: 144 files, about 15.4 MB
compressed (18.3 MB uncompressed), up from 108 files / 7.7 MB on
24 Dec. Excluded: `node_modules/`, `dist/`, `data/`,
`__pycache__/`, `users.json`, `sms_outbox.json`, `.env`,
`alerts.json`, `epiclim_ingested.csv` — no TEST artefacts and no
credentials ship. Verified with `unzip -l`: new files
(`build/backend/auth.py`, `sms.py`, `lab.py`, `pooled_forecast.py`,
`seed_demo_users.py`, `SMS-SETUP.md`, `AUTH-SETUP.md`,
`build/frontend/src/components/DistrictMap.tsx`,
`LoginSection.tsx`, `LabSection.tsx`,
`build/frontend/public/data/india_districts.geojson`,
`docs/LIVE-DATA.md`, `docs/LAB-LINK.md`,
`docs/THIN-STATE-FORECAST.md`, screenshots 24–33) are inside, and none
of the excluded files are. (The only `data/` path in the zip is
`build/frontend/public/data/india_districts.geojson` — the map shapes,
not the dataset folder.)

### Still not done — per limit

1. **Live data:** no public live feed exists, by finding, not by
   omission. IHIP is login-only; the path is a human weekly export via
   `docs/LIVE-DATA.md` → `POST /ingest`. NCDC PDFs are events only
   (week 37: 44 + 2 events) and must never be fed into `/ingest`.
   Stale: NCVBDC dengue to 28 Feb 2026; WHO SEARO Oct 2026 total
   1,04,004.
2. **Lab link:** no lab credentials are checked; IHIP lab user IDs come
   via the District Surveillance Officer. `verified` is always false
   on stored records. VRDL: do not quote 163 — 165 (Q.2269) / 167
   (Q.5545) sanctioned.
3. **SMS:** mock only. Real sending needs a Twilio account + the three
   credentials in `.env` + real recipient numbers; email alerts are
   not wired at all (Gmail send still to be built, and the TEST alert
   the test alert email is still unsent, awaiting
   confirmation).
4. **Auth:** JSON user store (hashes only) is a stand-in for a Postgres
   `users` table; demo passwords are DEMO ONLY and must be changed;
   JWT secret must be set (no default); no password reset, no audit log.
5. **District map:** shapes are Census-2011-era (Maharashtra 36
   districts); OSM tiles need internet; other states' matching is
   unverified beyond Maharashtra (live matched/unmatched counts are
   shown under the map for any state).
6. **Thin-state forecast:** UP backtest is a failure (MAE 160.8, RMSE
   851.0 — the 5,768-case week was missed); Telangana/Bihar MAEs are
   flattery (mostly-zero weeks); Bihar's forecast is stale (data ends
   2019); only dengue tested; the recursive 4-week forecast is weaker
   than the one-step backtest; no multi-step backtest run.

## Scrub — final project zip, content only (25 Dec 2026)

The final zip was scrubbed of everything that is not the project itself:
removed team names and roll numbers, the guide's name and title lines,
the college name and accreditation lines, the sustainable-development
goal label, the academic programme and review labels, the maturity-level
label (replaced with the neutral word "prototype"), the familiar form of
address for the guide (replaced with "a reviewer" / "if asked"), and the
personal alert email address (replaced with a placeholder). Files
changed: README.md, PROJECT-STRUCTURE.md, docs/RESULTS.md,
docs/PROJECT-QA.md (renamed from the old review Q&A file, with its team
and goal questions removed), docs/INDIA-OUTBREAK-SYSTEMS-COMPARISON
.md/.docx/.pdf, docs/FINAL-TEST.md, docs/OUTBREAK-TEST.md,
build/DAY-1-PLAN.md, build/backend/README.md, database.py,
TEST-INGEST-README.md, .env.example, sms.py, SMS-SETUP.md,
build/database/schema.sql, database/README.md,
build/nipah/nipah_aes_detection.py, build/frontend/index.html,
src/index.css, src/App.tsx, src/api.ts (localStorage keys renamed to
tracker_*), and the three Day 1 notebooks. Kept: the system name, all
code, APIs, numbers, forecasts, bed totals, Nipah clusters, heatmap/map,
login roles, SMS/lab/live-data workflows, screenshots, proofs,
comparison of Indian systems, and sources. National-system content was
kept (the national research council, the disease-control centre and the
rapid response teams are project content, not our team). Verification
after the scrub: frontend `npm run build` exit 0 (5.12 s); backend
health check live in CSV-fallback mode, status ok, trend Maharashtra
dengue 10,548 cases / 662 weeks; grep of all in-scope text files for
every removed term returns 0. Two known non-issues: the literal folder
names ending in `-project` / `-full-build.zip` remain as file paths
(renaming them would break the run instructions), and one three-letter
college-initial substring occurs by chance inside base64 PNG data in
build/notebooks/day2_xgboost_dengue_maharashtra_executed.ipynb — it is
image bytes, not text, and removing it would corrupt the plot. The
screenshots in docs/screenshots/ were taken before this scrub and may
still show the old header/footer badges visually; the live UI no longer
contains them. data/epiclim_clean.csv md5 unchanged:
0e89a886ad162a9a136ad761259dbbe4.

## Phase 1 — Data foundation (25 Dec 2026)

Built and verified live on PostgreSQL 16.16 (Ubuntu) in the sandbox.
Docker was NOT available in the sandbox, so the `docker compose up`
one-command path was NOT run live here — it must be run first on the
user's Windows laptop with Docker Desktop (see "Not verified" below).
Everything else below ran against real Postgres.

What was built (`db/` is new; `build/database/` is untouched legacy):
- `db/migrations/001_init.sql` — sources, districts (LGD code),
  disease_reports (live table), load_runs, live view
  v_disease_reports_live (excludes is_test rows in the database
  itself). TimescaleDB hypertable is created when the extension is
  installed; otherwise the table stays plain Postgres and loading
  still works (that is the path verified here — no TimescaleDB in
  the sandbox).
- `db/migrations/002_legacy_cases_weekly.sql` — migrates the old Day 3
  cases_weekly table if it exists; no-op on a fresh database.
- `db/migrations/003_model_runs_alerts.sql` — model_runs (seeded with
  the 4 verified Day 1/Day 2 scores) and alerts (Day 3 shape) so the
  backend's GET /models, GET /alerts work. Alert lifecycle is Phase 4.
- `db/migrate.py` — numbered migration runner, records versions.
- `db/load.py` — rewritten loader (stdlib + psycopg2 only). MD5
  identifies the file; a loaded MD5 is skipped; a new MD5 needs
  --accept-new-version; rows already present are never double-counted.
- `db/district_mapping.csv` (795 pairs) + `db/district_mapping_review.csv`
  (213 unmatched) — LGD codes from the Local Government Directory
  (lgdirectory.gov.in), 790 districts, published 25 Dec 2026, taken
  via the ramseraph opendata mirror (the official site's download
  page is a JavaScript app with no direct CSV link). Matching by
  normalised name within state; 582 matched, 213 unmatched,
  0 ambiguous. Unmatched are mostly post-2009 renames (Ahmednagar →
  Ahilyanagar, Aurangabad → Chhatrapati Sambhajinagar, Anantapur →
  Ananthapuramu), splits, and the 2020 Dadra/Daman merger — listed
  for human review, never guessed.
- `db/tests/test_load.py` — 14 tests (11 pure + 3 DB).
- `docker-compose.yml` (repo root) + `setup.sh` + `setup.ps1` —
  one-command setup, Postgres 16 pinned.
- `docs/VARIABLES.md` — Temp/preci/LAI definitions checked at Zenodo
  record 14580510 and Kaur et al. (arXiv:2501.18602): preci = daily
  precipitation in mm, LAI = vegetation proxy, Temp = average
  temperature in Kelvin. Aggregation UNCONFIRMED: Zenodo says daily,
  the paper says weekly cumulative / weekly mean — do not combine
  with live weather data until confirmed. LAI range 0–62 (3,995 rows
  above 7) is also inconsistent with the usual 0–7 scale.
- `LICENSES.md` — EpiClim CC BY 4.0 (confirmed via Zenodo API,
  license.id cc-by-4.0, open access), PostgreSQL, TimescaleDB,
  FastAPI, React, Leaflet, etc.
- Backend cleanup: CSV live-read removed (Postgres is the only
  source), demo accounts/passwords and the default JWT secret
  deleted, `seed_demo_users.py` deleted, backend SQL rewritten to
  the Phase 1 schema (disease_reports + districts). The backend's
  GET /trend, /states, /districts, /nipah/clusters, /models,
  /alerts and /data-status were verified live against Postgres
  (see below).

Real test output (pytest, all 14 passed in 3.49 s):
```
db/tests/test_load.py::test_file_shape PASSED
db/tests/test_load.py::test_all_dates_are_mondays PASSED
db/tests/test_load.py::test_exact_duplicate_groups PASSED
db/tests/test_load.py::test_same_key_duplicate_groups PASSED
db/tests/test_load.py::test_outlier_rule_past_only PASSED
db/tests/test_load.py::test_outlier_uses_no_future_information PASSED
db/tests/test_load.py::test_deaths_exceeds_cases_flags_not_rejects PASSED
db/tests/test_load.py::test_temp_flag_never_drops PASSED
db/tests/test_load.py::test_monday_validation_rejects_non_monday PASSED
db/tests/test_load.py::test_md5_identifies_file PASSED
db/tests/test_load.py::test_row_hash_is_stable PASSED
db/tests/test_load.py::test_migrations_empty_db PASSED
db/tests/test_load.py::test_migrations_with_legacy_table PASSED
db/tests/test_load.py::test_load_full_file_and_idempotency PASSED
14 passed in 3.49s
```

Real load output (fresh database, migrate + load):
```
applying: 001_init (001_init.sql) ... ok
applying: 002_legacy_cases_weekly (002_legacy_cases_weekly.sql) ... ok
applying: 003_model_runs_alerts (003_model_runs_alerts.sql) ... ok
file: data/epiclim_clean.csv  md5: 0e89a886ad162a9a136ad761259dbbe4
rows read: 8984
  exact duplicate groups: 20 rows flagged
  same-key groups: 496 groups, 1096 rows flagged
  outliers flagged: 91 (3762 rows had no earlier report in 52w)
  deaths>cases flagged: 0
  Temp implausible flagged: 282
Loaded: 8984 rows, skipped already-present: 0. load_runs id 1.
```
Re-running the loader: "Already loaded (load_runs id 1, status ok).
Nothing loaded twice." Verified counts in Postgres: disease_reports
8,984 rows / 796,427 cases; live view 8,984 rows; districts 795
(582 matched, 213 unmatched); outliers 91; Maharashtra dengue 378
rows / 10,548 cases.

Corrections applied (user, 25 Dec 2026):
- Duplicate counts are the EXTRA rows: flagging whole groups marks
  20 exact rows and 1,096 same-key rows (496 groups). Tests assert
  20 / 1,096 / 496. (One nuance: 9 same-key groups consist entirely
  of exact-duplicate rows, so only 487 distinct same-key group ids
  appear — the test asserts 487 and says why.)
- deaths > cases FLAGS, never rejects: 0 rows in this file.
- Outlier count is 91, not the earlier 90: the earlier count treated
  same-date rows as "earlier history". This loader uses strictly
  earlier dates only (same-week duplicates are not history), which
  flags 2 rows the old count missed (Chirang malaria 293, Thane ADD
  194) and unflags 1 (Cachar cholera 174). No-earlier count is 3,762,
  not 3,764 — the 2-row difference was not reproduced by any window
  variant tried (364/365/366 days); the loader documents its exact
  rule (strictly earlier, within 364 days) so the number is
  reproducible.
- MD5 identifies the file; a new version needs --accept-new-version.
  Verified: a one-value-changed copy was refused (exit 3), then
  loaded with the flag as exactly 1 new row, 8,983 skipped
  already-present. New versions ADD rows; they never rewrite history.
- Git initialised; commits after each working step (see `git log`).

Backend verified live against Postgres (uvicorn, port 8001):
- GET / → status ok, database_mode postgres.
- GET /trend?state=Maharashtra&disease=Dengue&weeks=1 →
  total_cases 10548, weeks_available 662, last week 2022-05-16: 33.
- GET /models → the 4 verified rows (Prophet 14.1/5.9, XGBoost 14.6/17.4).
- GET /states?disease=Dengue → Delhi 80,452 first; West Bengal 48,498.
- GET /districts?state=Maharashtra&disease=Dengue → Nagpur 879 top.
- GET /nipah/clusters → 44 clusters.
- GET /alerts → [] (empty, as it should be).
- GET /data-status → data_ends 2022-05-16, live_feed not_available.
- Zero HTTP 500s in the server log. One real failure found and
  fixed during this check: the backend still queried the old
  cases_weekly table (500 on /trend, /models, /data-status); its
  SQL was rewritten to disease_reports + districts and migration
  003 was added, then re-verified (all endpoints above).

Not verified / still open:
- The Docker one-command path (`docker compose up --build` /
  setup.sh / setup.ps1) was NOT run live — no Docker in the
  sandbox. Run on the laptop: `.\setup.ps1` (PowerShell, Docker
  Desktop running), then check the printed summary says 8,984 rows.
- The TimescaleDB hypertable path was NOT verified — no TimescaleDB
  in the sandbox; the plain-table fallback was verified instead.
  On the laptop the compose file uses the TimescaleDB image, so the
  hypertable should be created; check with
  `SELECT * FROM timescaledb_information.hypertables;`.
- The frontend was rebuilt (`npm run build`, 4.81 s, exit 0) but was
  NOT run against the live Postgres backend in this pass.
- POST /ingest was NOT tested live after the rewrite (it now runs
  uploads through db/load.py flagging). Test on the laptop with the
  TEST file before relying on it.
- `build/iomp-full-build.zip` (25 Dec 11:00) still contains the old
  backend with demo passwords and CSV-fallback — do not distribute
  it again; re-cut it from the cleaned tree or delete it.
- The old `build/database/` files are untouched legacy and are not
  used by the Phase 1 setup.
